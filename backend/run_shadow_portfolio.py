"""
魚尾每日模擬交易（Shadow Portfolio）入口——每個真實交易日跑一次，驅動所有「應該在這天
運作」的 strategy_version。

**必須排在 `signal_archive_returns` 之後執行**（見 app/signals/shadow_portfolio.py 檔頭
說明）——v1 策略的 mark_to_market_return_pct 依賴 `archive.update_signal_watch_returns()`
先跑過，這個函式由獨立的 `run_signal_archive_returns.py`（`signal_archive_returns.yml`
workflow，鏈在 daily_signals 完成之後）呼叫；`.github/workflows/shadow_portfolio.yml` 則是
`workflow_run` 鏈在 `Signal Archive Returns Update` 完成之後——也就是這支腳本被觸發時，
當天的市場資料、P3（Global Selector）、P4（每日觀察複核）都已經跑完，資料齊備。

用法：
    # 抓最新交易日（比照 archive.resolve_archive_as_of_trade_date）
    python run_shadow_portfolio.py

    # 手動指定日期（YYYY-MM-DD）
    python run_shadow_portfolio.py 2026-09-04

Exit code（比照 run_daily_signals.py 慣例）：
    0 = ok（至少一個 strategy_version 成功跑完；個別版本失敗會記在 log，不會讓整支腳本
        因為某一版本出錯就連帶讓其他版本也不跑——見 `_run_one_strategy_version` 的
        try/except 邊界）
    1 = no_data（DB 無該 target_date 的交易資料，或找不到任何最新交易日）
    3 = db_error（全部 strategy_version 都失敗，或 DB 連線/commit 等更基礎的例外）
"""
from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

logger = logging.getLogger(__name__)
BACKEND_DIR = Path(__file__).resolve().parent

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

EXIT_OK = 0
EXIT_NO_DATA = 1
EXIT_DB_ERROR = 3

# 兩個策略的新週期都以 2026-09-07 的收盤訊號作為起點；訂單於下一個
# 交易日 2026-09-08 才執行。9/7 同時是上一段回放的期末結算日。
V1_FROZEN_START_DATE = date(2026, 9, 7)

# FORWARD_V1_202609 從這一天（含）起才真正參與每日模擬交易——這個日期是
# 2026-09-07 是本輪明確指定的 Forward 起始訊號日；9/7 晚上產生訊號，
# 9/8 才是 BUY/SELL 的模擬成交日。
# 早於這個日期的 target_date，即使 self-healing 補跑到，也絕對不會對 FORWARD_V1_202609
# 產生任何決策/訂單——這是 spec Part 40「不要把過去幾天 backfill 當成 Forward Day」
# 的程式碼層保證，不只是操作流程上記得別這樣做。
FORWARD_V1_START_DATE = date(2026, 9, 7)

# 兩套策略都保留各自獨立的 shadow portfolio，並從同一個 9/7 訊號日開始
# forward test；它們不共用持倉或資金，不會互相覆蓋。
_FORWARD_V1_ENABLED = True


def _parse_target_date_from_argv(argv: list, db) -> "date | None":
    from app.signals import archive

    if len(argv) > 1 and argv[1].strip():
        return date.fromisoformat(argv[1].strip())
    return archive.resolve_archive_as_of_trade_date(db)


def _strategy_versions_for_date(target_date: date, SessionLocal=None) -> list[str]:
    """今天應該跑哪些 strategy_version。

    `v1_frozen` 的目前週期從 2026-09-07 開始；更早日期只保留給明確指定
    replay/backfill 的歷史分析，不會被每日 production runner 自動補進目前時間線。
    `FORWARD_V1_202609` 同樣從 2026-09-07 起加入每日 runner。
    """
    from app.signals import shadow_portfolio as sp

    versions = [sp.STRATEGY_VERSION] if target_date >= V1_FROZEN_START_DATE else []
    if _FORWARD_V1_ENABLED and target_date >= FORWARD_V1_START_DATE:
        versions.append(sp.STRATEGY_VERSION_FORWARD_V1)
    if SessionLocal is not None:
        from app.models import ShadowRepairRun

        with SessionLocal() as db:
            repair_versions = {
                version
                for run in db.query(ShadowRepairRun).filter(ShadowRepairRun.status == "ACTIVE").all()
                if target_date >= run.anchor_trade_date
                for version in (run.baseline_strategy_version, run.candidate_strategy_version)
                if version in sp.STRATEGY_PARAMS_BY_VERSION
            }
        for version in sorted(repair_versions):
            if version not in versions:
                versions.append(version)
    return versions


def _run_one_strategy_version(SessionLocal, sp, *, target_date: date, strategy_version: str) -> bool:
    """對單一 strategy_version 跑完整套每日流程。回傳是否成功；例外會被這裡吞掉
    （記 log），讓呼叫端可以繼續處理其他 strategy_version，不會因為某一版本出錯
    就讓整支腳本直接中止、連帶其他版本當天完全沒有機會執行。"""
    try:
        # Weekly cycle boundaries are settled on the first open of the next
        # week, before that day's pending orders or strategy decisions.  The
        # settlement uses the boundary day's low, then the same day's close
        # can generate the next cycle's T signal for T+1 execution.
        with SessionLocal() as db:
            reset_triggered = sp.check_and_apply_cycle_reset(
                db, target_date=target_date, strategy_version=strategy_version
            )
            db.commit()
            if reset_triggered:
                logger.info(
                    "[%s] weekly cycle settled on %s; new cycle starts on the same date",
                    strategy_version,
                    target_date,
                )

        with SessionLocal() as db:
            executed = sp.execute_pending_strategy_orders(db, target_date=target_date, strategy_version=strategy_version)
            db.commit()
            logger.info("[%s] execute_pending_strategy_orders: %s", strategy_version, executed)

        with SessionLocal() as db:
            decided = sp.run_daily_trading_strategy(db, target_date=target_date, strategy_version=strategy_version)
            db.commit()
            logger.info("[%s] run_daily_trading_strategy: %s", strategy_version, decided)

        with SessionLocal() as db:
            snapshot = sp.create_portfolio_daily_snapshot(db, target_date=target_date, strategy_version=strategy_version)
            db.commit()
            logger.info(
                "[%s] create_portfolio_daily_snapshot: equity=%.2f return_pct=%.2f%% positions=%d",
                strategy_version, snapshot.total_equity, snapshot.total_return_pct, snapshot.position_count,
            )

        params = sp.STRATEGY_PARAMS_BY_VERSION[strategy_version]
        if params.get("track_winners"):
            with SessionLocal() as db:
                updated = sp.update_winner_tracking(db, target_date=target_date, strategy_version=strategy_version)
                db.commit()
                if updated:
                    logger.info("[%s] update_winner_tracking: %d rows", strategy_version, updated)

        # Repair Lab is append-only and observational: it never changes the
        # active strategy's positions or orders.  When a baseline/candidate
        # pair is running, copy both completed states and all stock-level
        # decision differences into the repair timeline for this date.
        with SessionLocal() as db:
            from app.models import ShadowRepairRun
            from app.signals.shadow_repair_lab import (
                record_daily_diffs_for_run,
                record_daily_state_from_strategy,
            )

            repair_runs = db.query(ShadowRepairRun).filter(ShadowRepairRun.status == "ACTIVE").all()
            for repair_run in repair_runs:
                if strategy_version == repair_run.baseline_strategy_version:
                    record_daily_state_from_strategy(
                        db, run_id=repair_run.id, trade_date=target_date,
                        track="BASELINE", strategy_version=strategy_version,
                    )
                if strategy_version == repair_run.candidate_strategy_version:
                    record_daily_state_from_strategy(
                        db, run_id=repair_run.id, trade_date=target_date,
                        track="CANDIDATE", strategy_version=strategy_version,
                    )
                if strategy_version in {
                    repair_run.baseline_strategy_version,
                    repair_run.candidate_strategy_version,
                }:
                    record_daily_diffs_for_run(db, run=repair_run, trade_date=target_date)
            db.commit()

        return True
    except Exception:
        logger.exception("[%s] Shadow portfolio run failed: target_date=%s", strategy_version, target_date)
        return False


def main(argv: list) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        from app.database import SessionLocal, engine
        from app.signals import shadow_portfolio as sp
        from app.trading_calendar import (
            ensure_trading_calendar_tables,
            calendar_years_for,
            is_trading_day,
            sync_calendar_years,
        )
    except Exception:
        logger.exception("Failed to import shadow_portfolio modules")
        return EXIT_DB_ERROR

    try:
        sp.ensure_shadow_portfolio_tables(engine)
    except Exception:
        logger.exception("Failed to ensure shadow portfolio tables")
        return EXIT_DB_ERROR

    try:
        with SessionLocal() as db:
            target_date = _parse_target_date_from_argv(argv, db)
    except ValueError as exc:
        logger.error("Invalid target_date argv: %s", exc)
        return EXIT_DB_ERROR
    except Exception:
        logger.exception("Failed to resolve target_date")
        return EXIT_DB_ERROR

    if target_date is None:
        logger.info("No trading day resolvable from daily_price; nothing to do")
        return EXIT_NO_DATA

    try:
        ensure_trading_calendar_tables(engine)
        with SessionLocal() as db:
            sync_calendar_years(db, calendar_years_for(target_date), best_effort=True)
            has_trade_data = is_trading_day(db, target_date)
    except Exception:
        logger.exception("Failed to check trading day for target_date=%s", target_date)
        return EXIT_DB_ERROR

    if not has_trade_data:
        logger.info("target_date=%s has no daily_price rows; treating as non-trading day, skip", target_date)
        return EXIT_NO_DATA

    versions = _strategy_versions_for_date(target_date, SessionLocal)
    logger.info("Shadow portfolio run start: target_date=%s strategy_versions=%s", target_date, versions)

    if not versions:
        logger.info("No active strategy version for target_date=%s; skip", target_date)
        return EXIT_NO_DATA

    results = {v: _run_one_strategy_version(SessionLocal, sp, target_date=target_date, strategy_version=v) for v in versions}

    logger.info("Shadow portfolio run done: target_date=%s results=%s", target_date, results)
    if not any(results.values()):
        return EXIT_DB_ERROR
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))
