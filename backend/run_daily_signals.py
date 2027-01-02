"""
M23 每日異常訊號清單排程入口（spec §11.6）

GitHub Actions cron 在台北 19:00（UTC 11:00）觸發；
inline 同步跑 pipeline 後 exit。

用法：
    # 由 cron 觸發（target_date 依台北 19:00 分界自動解析）
    python run_daily_signals.py

    # 手動指定日期（YYYY-MM-DD）
    python run_daily_signals.py 2026-04-25

Exit code（spec §11.6）：
    0 = ok
    1 = no_data（DB 無候選資料 / target date 無交易資料）
    2 = llm_error（OpenAI 失敗、prompt 缺檔等）
    3 = db_error（DB 連線 / commit 失敗等其他例外）
    4 = partial_failure（snapshot 已保存，但部分候選或必要 stage 未完成）
"""

from __future__ import annotations

import logging
import sys
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)
BACKEND_DIR = Path(__file__).resolve().parent

# 確保 PYTHONPATH 找得到 app.* — 與 run_finmind_etl_sdk.py 一致
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


EXIT_OK = 0
EXIT_NO_DATA = 1
EXIT_LLM_ERROR = 2
EXIT_DB_ERROR = 3
EXIT_PARTIAL_FAILURE = 4
TAIPEI_TZ = ZoneInfo("Asia/Taipei")
SIGNALS_SAME_DAY_READY_TIME = time(hour=19, minute=0)


def _resolve_target_date_from_now() -> date:
    """依台北 19:00 分界決定預設 target date。

    規則與 API 的「當日訊號何時可用」一致：
      - 19:00 後：使用今天
      - 19:00 前：使用昨天

    這樣 cron 在 19:00 盤後跑時會產生當日 snapshot；
    若管理者在 19:00 前手動觸發且未帶日期，則仍保守使用昨天。
    """
    now_tpe = datetime.now(TAIPEI_TZ)
    if now_tpe.time() >= SIGNALS_SAME_DAY_READY_TIME:
        return now_tpe.date()
    return now_tpe.date() - timedelta(days=1)


def _parse_target_date_from_argv(argv: list) -> date:
    if len(argv) > 1 and argv[1].strip():
        return date.fromisoformat(argv[1].strip())
    return _resolve_target_date_from_now()


def _classify_exit_code(exc: BaseException) -> int:
    """把 pipeline 例外映射到 exit code。

    分類規則：
      - ValueError 訊息含 "no candidate" / "no data" / "no trade" → no_data (1)
      - 訊息含 "openai" / "llm" / "prompt" → llm_error (2)
      - 其他全部 → db_error (3)（含 SQLAlchemy / network / 未知）
    """
    msg = str(exc).lower()
    if isinstance(exc, ValueError) and any(
        keyword in msg for keyword in ("no candidate", "no data", "no trade")
    ):
        return EXIT_NO_DATA
    if any(keyword in msg for keyword in ("openai", "llm", "prompt")):
        return EXIT_LLM_ERROR
    return EXIT_DB_ERROR


def _terminal_job_exit_code(status: str, error_message: str | None = None) -> int:
    """Map the persisted job terminal state to the cron process exit code."""
    normalized = str(status or "").strip().lower()
    if normalized == "done":
        return EXIT_OK
    if normalized == "partial_failure":
        return EXIT_PARTIAL_FAILURE
    if normalized == "failed":
        return _classify_exit_code(
            RuntimeError(error_message or "signal generation job failed")
        )
    return EXIT_DB_ERROR


def main(argv: list) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        target_date = _parse_target_date_from_argv(argv)
    except ValueError as exc:
        logger.error("Invalid target_date argv: %s", exc)
        return EXIT_DB_ERROR

    logger.info("Daily signals pipeline start: target_date=%s", target_date)

    try:
        from app.database import SessionLocal, engine
        from app.models import SignalGenerationJob
        from app.observation_schema import ensure_observation_tables
        from app.outcome_schema import ensure_outcome_tables
        from app.signals.outcome_metrics import refresh_incremental_outcomes
        from app.signals.jev_shadow import ensure_jev_cache_table
        from app.signals.pipeline import run_signal_pipeline_sync
        from app.trading_calendar import (
            ensure_trading_calendar_tables,
            calendar_years_for,
            is_trading_day,
            sync_calendar_years,
        )
    except Exception:
        logger.exception("Failed to import pipeline modules")
        return EXIT_DB_ERROR

    # target_date 必須是「確實有交易資料」的那一天才跑完整 pipeline；
    # 候選池的 ingest_data 是用 `trade_date <= target_date` 抓「最近一個交易日」，
    # 週末/國定假日若不在此攔下，會直接沿用上個交易日的資料重跑一次分析
    # （白白多打一次 LLM，還多一次觸發下游驗證失敗的機會）。
    try:
        ensure_trading_calendar_tables(engine)
        with SessionLocal() as db:
            sync_calendar_years(db, calendar_years_for(target_date), best_effort=True)
            has_trade_data = is_trading_day(db, target_date)
    except Exception:
        logger.exception("Failed to check trading day for target_date=%s", target_date)
        return EXIT_DB_ERROR

    if not has_trade_data:
        logger.info(
            "target_date=%s has no daily_price rows; treating as non-trading day, skip",
            target_date,
        )
        return EXIT_NO_DATA

    job_id = str(uuid.uuid4())

    try:
        ensure_observation_tables(engine)
        ensure_outcome_tables(engine)
        ensure_jev_cache_table(engine)
    except Exception:
        logger.exception("Failed to ensure P4/P6/Jev additive signal tables")
        return EXIT_DB_ERROR

    # 建 SignalGenerationJob（triggered_by="cron"）
    try:
        with SessionLocal() as db:
            db.add(
                SignalGenerationJob(
                    job_id=job_id,
                    snapshot_date=target_date,
                    triggered_by="cron",
                    status="pending",
                    current_stage=None,
                    progress_pct=0,
                    progress_label="排程中",
                    started_at=datetime.utcnow(),
                )
            )
            db.commit()
    except Exception:
        logger.exception("Failed to create SignalGenerationJob row")
        return EXIT_DB_ERROR

    # Inline 跑 pipeline（cron 環境不需要 BackgroundTasks）
    try:
        run_signal_pipeline_sync(job_id=job_id, target_date=target_date)
        with SessionLocal() as db:
            refresh_incremental_outcomes(db)
            terminal_job = db.get(SignalGenerationJob, job_id)
            if terminal_job is None:
                logger.error("SignalGenerationJob disappeared after pipeline: %s", job_id)
                return EXIT_DB_ERROR
            terminal_exit = _terminal_job_exit_code(
                terminal_job.status,
                terminal_job.error_message,
            )
            if terminal_exit != EXIT_OK:
                logger.error(
                    "Daily signals pipeline incomplete: job_id=%s target=%s "
                    "status=%s exit_code=%s error=%s",
                    job_id,
                    target_date,
                    terminal_job.status,
                    terminal_exit,
                    terminal_job.error_message,
                )
                return terminal_exit
    except Exception as exc:
        code = _classify_exit_code(exc)
        logger.error(
            "Pipeline failed: job_id=%s target=%s exit_code=%s",
            job_id,
            target_date,
            code,
        )
        return code

    logger.info("Daily signals pipeline ok: job_id=%s target=%s", job_id, target_date)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))
