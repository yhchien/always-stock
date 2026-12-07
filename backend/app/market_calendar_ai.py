"""AI interpretation, bounded direction review, and factor recovery.

The deterministic rule/model remains the numeric foundation.  The daily job
adds a structured AI interpretation after the baseline forecast, converts it
to a small auditable vote, and allows only the narrow overbought-risk guard to
adjust a conflicting binary direction.  Recovery results are evidence only;
the daily job validates them and requires complete factors before forecasting.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from openai import OpenAI

from app.settings import get_openai_api_key, get_openai_model

logger = logging.getLogger(__name__)

PROMPT_VERSION = "market-calendar-v2"
AI_OVERLAY_VERSION = "market-calendar-ai-overlay-v1"
PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "market-calendar-v1.md"
RECOVERY_PROMPT_VERSION = "market-calendar-recovery-v1"
RECOVERY_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "market-calendar-recovery-v1.md"
DEFAULT_TIMEOUT_SECONDS = 45.0
RECOVERY_TIMEOUT_SECONDS = 90.0

RECOVERY_WEB_SEARCH_TOOL = {
    "type": "web_search",
    "external_web_access": True,
    "search_context_size": "high",
    "filters": {
        "allowed_domains": [
            "taifex.com.tw",
            "twse.com.tw",
            "cbc.gov.tw",
            "cboe.com",
            "fred.stlouisfed.org",
            "home.treasury.gov",
            "finance.yahoo.com",
            "stooq.com",
            "nasdaq.com",
            "cmegroup.com",
            "wantgoo.com",
            "finabase.io",
            "trading-commodity.com",
            "investing.com",
            "barchart.com",
            "marketwatch.com",
            "apnews.com",
            "reuters.com",
            "cnbc.com",
            "portfolio-terminal.com",
            "metacap.si",
        ]
    },
}

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "bullish_factors": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "factor": {"type": "string"},
                    "observation": {"type": "string"},
                    "interpretation": {"type": "string"},
                },
                "required": ["factor", "observation", "interpretation"],
            },
        },
        "bearish_factors": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "factor": {"type": "string"},
                    "observation": {"type": "string"},
                    "interpretation": {"type": "string"},
                },
                "required": ["factor", "observation", "interpretation"],
            },
        },
        "regime": {"type": "string"},
        "rule_alignment": {"type": "string"},
        "ai_bias": {"type": "string", "enum": ["偏漲", "偏跌", "中性", "資料不足"]},
        "magnitude_comment": {"type": "string"},
        "risks": {"type": "array", "items": {"type": "string"}},
        "missing_factors": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "summary",
        "bullish_factors",
        "bearish_factors",
        "regime",
        "rule_alignment",
        "ai_bias",
        "magnitude_comment",
        "risks",
        "missing_factors",
    ],
}

RECOVERY_RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "status": {"type": "string", "enum": ["recovered", "partial", "not_found"]},
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "column": {"type": "string"},
                    "value": {"type": ["number", "null"]},
                    "unit": {"type": "string"},
                    "observed_date": {"type": "string"},
                    "source_url": {"type": "string"},
                    "source_name": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": [
                    "column",
                    "value",
                    "unit",
                    "observed_date",
                    "source_url",
                    "source_name",
                    "evidence",
                ],
            },
        },
        "unresolved": {"type": "array", "items": {"type": "string"}},
        "search_notes": {"type": "string"},
    },
    "required": ["status", "results", "unresolved", "search_notes"],
}


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _load_recovery_prompt() -> str:
    return RECOVERY_PROMPT_PATH.read_text(encoding="utf-8")


def recover_missing_market_calendar_factors(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ask an enabled web-search agent to recover missing factor values.

    This is deliberately separate from the interpretation call.  The agent
    may search for sources, but it cannot change the forecast direction.  The
    caller must validate the returned date/value/source and decide whether the
    row has reached 100% completeness.
    """
    api_key = get_openai_api_key()
    if not api_key:
        return {
            "status": "unavailable",
            "results": [],
            "unresolved": payload.get("missing_columns", []),
            "search_notes": "OPENAI_API_KEY 未設定",
            "source": "recovery_unavailable",
            "prompt_version": RECOVERY_PROMPT_VERSION,
            "model": None,
            "response_id": None,
        }

    model = (
        os.getenv("MARKET_CALENDAR_RECOVERY_MODEL", "").strip()
        or os.getenv("OPENAI_MODEL", "").strip()
        or "gpt-5.4-mini"
    )
    try:
        client = OpenAI(api_key=api_key, timeout=RECOVERY_TIMEOUT_SECONDS, max_retries=0)
        response = client.responses.create(
            model=model,
            instructions=_load_recovery_prompt(),
            input=json.dumps(payload, ensure_ascii=False, default=str),
            tools=[RECOVERY_WEB_SEARCH_TOOL],
            # Recovery must perform a live search; a prompt alone would leave
            # web search optional and could return a remembered value.
            tool_choice="required",
            include=["web_search_call.action.sources"],
            max_output_tokens=5000,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "market_calendar_factor_recovery",
                    "description": "Machine-readable recovery evidence for missing market-calendar factors.",
                    "strict": True,
                    "schema": RECOVERY_RESPONSE_SCHEMA,
                }
            },
        )
        raw = getattr(response, "output_text", "") or ""
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("AI recovery response is not a JSON object")
        result["source"] = "openai_web_search"
        result["prompt_version"] = RECOVERY_PROMPT_VERSION
        result["model"] = model
        result["response_id"] = getattr(response, "id", None)
        return result
    except Exception as exc:
        logger.exception("market-calendar factor recovery failed")
        return {
            "status": "unavailable",
            "results": [],
            "unresolved": payload.get("missing_columns", []),
            "search_notes": f"AI recovery failed: {type(exc).__name__}",
            "source": "recovery_error",
            "prompt_version": RECOVERY_PROMPT_VERSION,
            "model": model,
            "response_id": None,
        }


def _fallback(payload: Dict[str, Any], reason: str) -> Dict[str, Any]:
    baseline = payload.get("baseline_prediction", {})
    evidence = payload.get("deterministic_evidence", [])
    bullish = [item for item in evidence if item.get("direction") == "偏漲"]
    bearish = [item for item in evidence if item.get("direction") == "偏跌"]
    return {
        "summary": "AI 解讀目前不可用，以下沿用程式整理的因素證據。",
        "bullish_factors": bullish,
        "bearish_factors": bearish,
        "regime": "資料解讀 fallback",
        "rule_alignment": "以程式規則預測為準",
        "ai_bias": baseline.get("predicted_binary", "資料不足"),
        "magnitude_comment": "沿用程式預估幅度，未由 AI 調整。",
        "risks": ["AI 解讀服務不可用：" + reason],
        "missing_factors": [],
        "source": "deterministic_fallback",
        "prompt_version": PROMPT_VERSION,
        "model": None,
        "response_id": None,
    }


def score_market_calendar_ai(
    interpretation: Dict[str, Any],
    *,
    baseline_binary: str,
    rule_expected_return: Optional[float],
    factor_values: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Convert the structured AI interpretation into a bounded vote.

    The model never supplies a numeric return and cannot freely replace the
    deterministic forecast.  Its output is reduced to a small, auditable
    score used only when the rule layer and the factor interpretation disagree.
    This also makes historical replay possible without calling the model again.
    """
    if interpretation.get("source") == "deterministic_fallback":
        return {
            "version": AI_OVERLAY_VERSION,
            "score": 0,
            "direction": "中性",
            "bullish_factor_count": 0,
            "bearish_factor_count": 0,
            "baseline_binary": baseline_binary,
            "adjusted_binary": baseline_binary,
            "overbought_context": False,
            "applied": False,
            "reason": "AI unavailable; deterministic forecast preserved",
        }

    ai_bias = str(interpretation.get("ai_bias") or "資料不足")
    bullish_count = min(3, len(interpretation.get("bullish_factors") or []))
    bearish_count = min(3, len(interpretation.get("bearish_factors") or []))
    score = {"偏漲": 2, "偏跌": -2}.get(ai_bias, 0)
    if bullish_count - bearish_count >= 2:
        score += 1
    elif bearish_count - bullish_count >= 2:
        score -= 1

    regime = str(interpretation.get("regime") or "")
    if any(word in regime for word in ("風險升高", "風險偏高", "風險增加")):
        score -= 1
    elif any(word in regime for word in ("超跌反彈", "反彈延續", "趨勢延續")):
        score += 1

    alignment = str(interpretation.get("rule_alignment") or "")
    if "不一致" in alignment or "衝突" in alignment:
        if ai_bias == "偏漲":
            score += 1
        elif ai_bias == "偏跌":
            score -= 1

    score = max(-4, min(4, score))
    direction = "偏漲" if score >= 2 else "偏跌" if score <= -2 else "中性"

    values = factor_values or {}

    def number(name: str) -> Optional[float]:
        try:
            value = values.get(name)
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    # This is deliberately a narrow risk gate, not a general AI veto.  It
    # targets the failure mode where a small positive night session reverses a
    # weak rule estimate even though Taiwan is already extended and buying
    # support is deteriorating.
    ret_5d = number("ret_5d")
    kdj_j = number("kdj_j")
    close_vs_ma20 = number("close_vs_ma20")
    margin_buy_change = number("margin_purchase_buy_change_pct")
    mtx_net_oi_change = number("mtx_net_oi_change")
    overbought_context = (
        ret_5d is not None
        and kdj_j is not None
        and close_vs_ma20 is not None
        and ret_5d >= 6.0
        and kdj_j >= 90.0
        and close_vs_ma20 >= 0.03
        and (
            (margin_buy_change is not None and margin_buy_change < 0.0)
            or (mtx_net_oi_change is not None and mtx_net_oi_change < 0.0)
        )
    )

    # A neutral/bearish AI read only vetoes a weak bullish flip in the narrow
    # overbought context above.  The symmetric bullish override requires an
    # explicit positive AI vote and a non-negative rule estimate.
    adjusted_binary = baseline_binary
    reason = "AI score recorded; baseline direction preserved"
    if (
        baseline_binary == "偏漲"
        and rule_expected_return is not None
        and rule_expected_return <= 0.0
        and direction != "偏漲"
        and bearish_count >= bullish_count
        and overbought_context
    ):
        adjusted_binary = "偏跌"
        reason = "AI neutral/bearish vetoed a weak bullish flip in an overbought, weakening-support context"
    elif (
        baseline_binary == "偏跌"
        and rule_expected_return is not None
        and rule_expected_return >= 0.0
        and direction == "偏漲"
    ):
        adjusted_binary = "偏漲"
        reason = "AI positive vote confirmed a non-negative rule estimate"

    return {
        "version": AI_OVERLAY_VERSION,
        "score": score,
        "direction": direction,
        "bullish_factor_count": bullish_count,
        "bearish_factor_count": bearish_count,
        "baseline_binary": baseline_binary,
        "adjusted_binary": adjusted_binary,
        "overbought_context": overbought_context,
        "applied": adjusted_binary != baseline_binary,
        "reason": reason,
    }


def interpret_market_calendar(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Call the AI interpreter, or return a deterministic explanation."""
    api_key = get_openai_api_key()
    if not api_key:
        return _fallback(payload, "OPENAI_API_KEY 未設定")

    model = os.getenv("MARKET_CALENDAR_AI_MODEL", get_openai_model()).strip()
    try:
        client = OpenAI(api_key=api_key, timeout=DEFAULT_TIMEOUT_SECONDS, max_retries=0)
        response = client.responses.create(
            model=model,
            instructions=_load_prompt(),
            input=json.dumps(payload, ensure_ascii=False, default=str),
            max_output_tokens=4000,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "market_calendar_interpretation",
                    "description": "Structured interpretation of market-calendar factors.",
                    "strict": True,
                    "schema": RESPONSE_SCHEMA,
                }
            },
        )
        raw = getattr(response, "output_text", "") or ""
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("AI response is not a JSON object")
        result["source"] = "openai"
        result["prompt_version"] = PROMPT_VERSION
        result["model"] = model
        result["response_id"] = getattr(response, "id", None)
        return result
    except Exception as exc:  # daily forecast must survive AI outage
        logger.exception("market-calendar AI interpretation failed")
        return _fallback(payload, type(exc).__name__)
