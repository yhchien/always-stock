"""Repair the 2026-12-28 Hua Cheng soft P4 stop in the v1 shadow portfolio.

The new P4 rule gives one CAUTION review to a risk-off accelerated stop when
relative strength and the daily close remain strong.  This bounded repair
reopens the exact production episode, cancels the not-yet-executed v1 SELL,
and rebuilds that day's shadow snapshot.  It is dry-run by default.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import Any

from app.database import SessionLocal
from app.models import (
    DailyPrice,
    ShadowStrategyDailyDecision,
    ShadowStrategyOrder,
    SignalObservation,
    SignalObservationArchive,
    SignalObservationReview,
    SignalSnapshot,
    SignalWatchCompletedArchive,
    SignalWatchHit,
    SignalWatchStoppedObservation,
)
from app.signals import observation_lifecycle as lifecycle
from app.signals import shadow_portfolio


STOCK_ID = "1519"
REVIEW_DATE = date(2026, 12, 28)
FIRST_SEEN_DATE = date(2026, 12, 18)
OBSERVATION_ID = 872
STRATEGY_VERSION = "v1_frozen"
SELL_ORDER_ID = 1356
SHADOW_DECISION_ID = 51611
DEFER_REASON = lifecycle.RISK_OFF_SOFT_STOP_REASON


def _snapshot_item(db, snapshot_date: date) -> dict[str, Any]:
    snapshot = (
        db.query(SignalSnapshot)
        .filter(SignalSnapshot.snapshot_date == snapshot_date)
        .one()
    )
    item = next(
        item
        for item in (snapshot.watchlist or [])
        if str(item.get("stock") or item.get("stock_id") or "") == STOCK_ID
    )
    item["_job_id"] = snapshot.job_id
    item["_generated_at"] = snapshot.generated_at
    return item


def _price_rows(db) -> list[DailyPrice]:
    return (
        db.query(DailyPrice)
        .filter(
            DailyPrice.stock_id == STOCK_ID,
            DailyPrice.trade_date >= FIRST_SEEN_DATE,
            DailyPrice.trade_date <= REVIEW_DATE,
            DailyPrice.close_price.isnot(None),
        )
        .order_by(DailyPrice.trade_date.asc())
        .all()
    )


def _restore_hit(db) -> SignalWatchHit | None:
    existing = (
        db.query(SignalWatchHit)
        .filter(
            SignalWatchHit.stock_id == STOCK_ID,
            SignalWatchHit.snapshot_date == FIRST_SEEN_DATE,
        )
        .one_or_none()
    )
    if existing is not None:
        return None

    item = _snapshot_item(db, FIRST_SEEN_DATE)
    prices = _price_rows(db)
    if not prices:
        raise RuntimeError("no Hua Cheng daily prices for the observation episode")
    baseline_price = float(prices[0].close_price)
    returns = [
        ((float(row.close_price) - baseline_price) / baseline_price * 100.0, row)
        for row in prices
    ]
    max_positive, max_positive_row = max(returns, key=lambda pair: pair[0])
    max_negative, max_negative_row = min(returns, key=lambda pair: pair[0])
    latest = prices[-1]
    return_pct = (float(latest.close_price) - baseline_price) / baseline_price * 100.0

    row = SignalWatchHit(
        snapshot_date=FIRST_SEEN_DATE,
        stock_id=STOCK_ID,
        stock_name=str(item.get("name") or "華城"),
        signal_type=str(item.get("type") or "LEADER"),
        industry_name=item.get("industry"),
        sub_industry=item.get("sub_industry"),
        business_summary=item.get("business_summary"),
        reason=str(item.get("reason") or ""),
        recommendation_thesis=item.get("recommendation_thesis"),
        relative_advantage=item.get("relative_advantage"),
        margin_analysis=item.get("margin_analysis"),
        market_resilience=item.get("market_resilience"),
        market_context_reason=item.get("market_context_reason"),
        theme=item.get("theme") or {},
        group_info=item.get("group_info") or {},
        leader_check=item.get("leader_check") or {},
        signals=item.get("signals") or {},
        signal_metrics=item.get("signal_metrics"),
        prompt_version=item.get("prompt_version") or "v1",
        baseline_trade_date=FIRST_SEEN_DATE,
        baseline_price=baseline_price,
        latest_eval_trade_date=REVIEW_DATE,
        latest_eval_price=float(latest.close_price),
        return_pct=return_pct,
        max_positive_return_pct=max_positive,
        max_positive_return_trade_date=max_positive_row.trade_date,
        max_negative_return_pct=max_negative,
        max_negative_return_trade_date=max_negative_row.trade_date,
        snapshot_generated_at=item.get("_generated_at"),
        job_id=item.get("_job_id"),
    )
    db.add(row)
    db.flush()
    return row


def _prior_reviews(db) -> list[dict[str, Any]]:
    rows = (
        db.query(SignalObservationReview)
        .filter(
            SignalObservationReview.observation_id == OBSERVATION_ID,
            SignalObservationReview.review_date < REVIEW_DATE,
            SignalObservationReview.decision != lifecycle.DECISION_FAILED,
        )
        .order_by(SignalObservationReview.review_date.asc())
        .all()
    )
    return [lifecycle._review_to_state_dict(row) for row in rows]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="write the bounded production repair")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        observation = db.get(SignalObservation, OBSERVATION_ID)
        review = (
            db.query(SignalObservationReview)
            .filter(
                SignalObservationReview.observation_id == OBSERVATION_ID,
                SignalObservationReview.review_date == REVIEW_DATE,
            )
            .one()
        )
        sell_order = db.get(ShadowStrategyOrder, SELL_ORDER_ID)
        daily_decision = db.get(ShadowStrategyDailyDecision, SHADOW_DECISION_ID)

        if observation is None or observation.stock_id != STOCK_ID:
            raise RuntimeError("unexpected Hua Cheng observation target")
        if observation.started_signal_date != FIRST_SEEN_DATE:
            raise RuntimeError("unexpected Hua Cheng episode start date")
        if observation.status != lifecycle.STATUS_STOPPED:
            raise RuntimeError(f"expected STOPPED observation, got {observation.status}")
        if review.decision != lifecycle.DECISION_STOP:
            raise RuntimeError(f"expected original STOP review, got {review.decision}")
        if review.reason_codes != ["RISK_OFF_ACCELERATED_MOMENTUM_AND_CATALYST_FAILURE"]:
            raise RuntimeError(f"unexpected original P4 reason: {review.reason_codes}")
        if sell_order is None:
            raise RuntimeError("missing Hua Cheng v1 SELL order")
        if (
            sell_order.strategy_version != STRATEGY_VERSION
            or sell_order.stock_id != STOCK_ID
            or sell_order.action != "SELL"
            or sell_order.status != "PENDING"
        ):
            raise RuntimeError("unexpected Hua Cheng v1 SELL order state")
        if daily_decision is None:
            raise RuntimeError("missing Hua Cheng v1 daily decision")
        if (
            daily_decision.strategy_version != STRATEGY_VERSION
            or daily_decision.stock_id != STOCK_ID
            or daily_decision.action != "SELL"
            or daily_decision.action_reason != "P4_STOP"
        ):
            raise RuntimeError("unexpected Hua Cheng v1 daily decision state")

        evidence = dict(review.backend_evidence_json or {})
        external = review.external_assessment_json
        decision = lifecycle.decide_observation_action(
            current_backend_evidence=evidence,
            external_thesis_assessment=external,
            latest_valid_reviews=_prior_reviews(db),
            current_observation={
                "status": observation.status,
                "baseline_quality": observation.baseline_quality,
                "pending_stop_status": observation.pending_stop_status,
                "pending_stop_reason": observation.pending_stop_reason,
                "pending_stop_review_count": observation.pending_stop_review_count,
                "pending_stop_trigger_snapshot": observation.pending_stop_trigger_snapshot,
            },
        )
        if decision.decision != lifecycle.DECISION_CAUTION:
            raise RuntimeError(f"new P4 logic did not defer stop: {decision.decision}")
        if DEFER_REASON not in decision.reason_codes:
            raise RuntimeError(f"missing defer reason in new P4 decision: {decision.reason_codes}")

        archive_count = (
            db.query(SignalObservationArchive)
            .filter(
                SignalObservationArchive.observation_id == OBSERVATION_ID,
                SignalObservationArchive.archived_date == REVIEW_DATE,
            )
            .count()
        )
        stopped_archive_count = (
            db.query(SignalWatchStoppedObservation)
            .filter(
                SignalWatchStoppedObservation.stock_id == STOCK_ID,
                SignalWatchStoppedObservation.first_seen_date == FIRST_SEEN_DATE,
                SignalWatchStoppedObservation.completed_trade_date == REVIEW_DATE,
                SignalWatchStoppedObservation.closure_reason == "p4_stopped",
            )
            .count()
        )
        completed_archive_count = (
            db.query(SignalWatchCompletedArchive)
            .filter(
                SignalWatchCompletedArchive.stock_id == STOCK_ID,
                SignalWatchCompletedArchive.first_seen_date == FIRST_SEEN_DATE,
                SignalWatchCompletedArchive.completed_trade_date == REVIEW_DATE,
                SignalWatchCompletedArchive.closure_reason == "p4_stopped",
            )
            .count()
        )
        hit_exists = (
            db.query(SignalWatchHit)
            .filter(
                SignalWatchHit.stock_id == STOCK_ID,
                SignalWatchHit.snapshot_date == FIRST_SEEN_DATE,
            )
            .count()
        )

        print(
            f"Hua Cheng {REVIEW_DATE}: {review.decision} -> {decision.decision}; "
            f"reason={decision.reason_codes}"
        )
        print(
            "targets: "
            f"observation={observation.id}, review={review.id}, "
            f"sell_order={sell_order.id}, daily_decision={daily_decision.id}, "
            f"p4_archive={archive_count}, stopped_archive={stopped_archive_count}, "
            f"completed_archive={completed_archive_count}, hit_exists={bool(hit_exists)}"
        )
        if not args.execute:
            print("dry-run: no production rows changed")
            return 0

        restored_hit = _restore_hit(db)
        if restored_hit is not None:
            print("restored Hua Cheng 2026-12-18 watch hit")

        db.query(SignalObservationArchive).filter(
            SignalObservationArchive.observation_id == OBSERVATION_ID,
            SignalObservationArchive.archived_date == REVIEW_DATE,
        ).delete(synchronize_session=False)
        for model in (SignalWatchStoppedObservation, SignalWatchCompletedArchive):
            db.query(model).filter(
                model.stock_id == STOCK_ID,
                model.first_seen_date == FIRST_SEEN_DATE,
                model.completed_trade_date == REVIEW_DATE,
                model.closure_reason == "p4_stopped",
            ).delete(synchronize_session=False)

        observation.status = lifecycle.STATUS_CAUTION
        observation.latest_decision = decision.decision
        observation.last_review_date = REVIEW_DATE
        observation.stopped_at = None
        observation.stop_reason_code = None
        observation.stop_reason = None
        observation.stop_confirm_count = 0
        observation.consecutive_caution_count = (
            lifecycle._consecutive_caution_count(_prior_reviews(db)) + 1
        )
        observation.pending_stop_status = None
        observation.pending_stop_reason = None
        observation.pending_stop_since = None
        observation.pending_stop_trigger_snapshot = None
        observation.pending_stop_review_count = 0
        observation.latest_snapshot_json = {
            "review_date": REVIEW_DATE.isoformat(),
            "decision": decision.decision,
            "backend_evidence": evidence,
            "external_assessment": external,
        }
        lifecycle._upsert_review(
            db,
            observation=observation,
            review_date=REVIEW_DATE,
            decision=decision,
            backend_evidence=evidence,
            external_assessment=external,
            market_context=review.market_context_json or {},
            existing=review,
        )

        sell_order.status = "CANCELLED"
        sell_order.reason = (
            sell_order.reason or "P4_STOP"
        ) + "；已套用 P4 軟性停止緩衝，保留華城觀察"
        daily_decision.action = "HOLD"
        daily_decision.action_reason = "修正：RISK_OFF 軟性停止緩衝，保留華城觀察"
        daily_decision.p4_decision = decision.decision
        daily_decision.scheduled_execution_date = None
        # Flush the cancelled order before the derived snapshot counts pending
        # orders.  This keeps the snapshot consistent even with a session that
        # has already issued bulk-delete operations above.
        db.flush()
        shadow_portfolio.create_portfolio_daily_snapshot(
            db, target_date=REVIEW_DATE, strategy_version=STRATEGY_VERSION
        )
        db.commit()
        print("production repair committed")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
