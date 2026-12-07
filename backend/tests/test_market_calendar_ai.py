from app.market_calendar_ai import score_market_calendar_ai


def test_neutral_ai_vetoes_weak_bullish_overnight_flip():
    interpretation = {
        "source": "openai",
        "ai_bias": "中性",
        "bullish_factors": [{"factor": str(i)} for i in range(3)],
        "bearish_factors": [{"factor": str(i)} for i in range(3)],
        "regime": "震盪整理",
        "rule_alignment": "根據程式規則預測，震盪情況與因素解讀一致。",
    }

    result = score_market_calendar_ai(
        interpretation,
        baseline_binary="偏漲",
        rule_expected_return=-0.18,
        factor_values={
            "ret_5d": 7.38,
            "kdj_j": 105.98,
            "close_vs_ma20": 0.0375,
            "margin_purchase_buy_change_pct": -8.37,
            "mtx_net_oi_change": -1351.0,
        },
    )

    assert result["score"] == 0
    assert result["direction"] == "中性"
    assert result["overbought_context"] is True
    assert result["adjusted_binary"] == "偏跌"
    assert result["applied"] is True


def test_strong_ai_bullish_vote_can_confirm_non_negative_rule():
    interpretation = {
        "source": "openai",
        "ai_bias": "偏漲",
        "bullish_factors": [{"factor": str(i)} for i in range(3)],
        "bearish_factors": [],
        "regime": "超跌反彈",
        "rule_alignment": "因素解讀與程式規則一致。",
    }

    result = score_market_calendar_ai(
        interpretation,
        baseline_binary="偏跌",
        rule_expected_return=0.2,
    )

    assert result["score"] == 4
    assert result["direction"] == "偏漲"
    assert result["adjusted_binary"] == "偏漲"
    assert result["applied"] is True


def test_neutral_ai_does_not_override_non_overbought_rebound():
    interpretation = {
        "source": "openai",
        "ai_bias": "中性",
        "bullish_factors": [{"factor": str(i)} for i in range(3)],
        "bearish_factors": [{"factor": str(i)} for i in range(3)],
        "regime": "震盪整理",
        "rule_alignment": "訊號互相衝突。",
    }

    result = score_market_calendar_ai(
        interpretation,
        baseline_binary="偏漲",
        rule_expected_return=-1.08,
        factor_values={
            "ret_5d": 1.2,
            "kdj_j": 76.0,
            "close_vs_ma20": -0.01,
            "margin_purchase_buy_change_pct": -8.0,
            "mtx_net_oi_change": -1000.0,
        },
    )

    assert result["overbought_context"] is False
    assert result["adjusted_binary"] == "偏漲"
    assert result["applied"] is False


def test_ai_fallback_never_changes_deterministic_forecast():
    result = score_market_calendar_ai(
        {
            "source": "deterministic_fallback",
            "ai_bias": "偏跌",
            "bullish_factors": [],
            "bearish_factors": [],
        },
        baseline_binary="偏漲",
        rule_expected_return=-1.0,
    )

    assert result["score"] == 0
    assert result["adjusted_binary"] == "偏漲"
    assert result["applied"] is False
