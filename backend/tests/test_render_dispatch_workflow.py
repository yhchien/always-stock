from datetime import date

import pytest

from scripts.render_dispatch_workflow import build_inputs, market_calendar_target


def test_market_calendar_saturday_targets_monday():
    assert market_calendar_target(date(2026, 12, 5)) == date(2026, 12, 7)


def test_market_calendar_weekday_targets_same_day():
    assert market_calendar_target(date(2026, 12, 2)) == date(2026, 12, 2)


def test_build_inputs_for_etl():
    assert build_inputs("daily_etl_update.yml", date(2026, 12, 1)) == {
        "target_date": "2026-12-01"
    }


def test_build_inputs_for_margin_has_no_inputs():
    assert build_inputs("margin_trade_backfill.yml", None) == {}


def test_unknown_workflow_is_rejected():
    with pytest.raises(ValueError):
        build_inputs("unknown.yml", None)
