"""`app.trading_calendar.is_trading_day` —— 單一權威的交易日判斷。"""
from __future__ import annotations

from datetime import date

from app.models import DailyPrice
from app.trading_calendar import (
    STATUS_CLOSED,
    STATUS_OPEN,
    get_calendar_status,
    is_trading_day,
    next_open_day,
    sync_calendar_year,
    upsert_override,
)


def test_is_trading_day_true_when_daily_price_exists(db):
    db.add(DailyPrice(stock_id="2330", trade_date=date(2026, 8, 7), close_price=100.0))
    db.commit()
    assert is_trading_day(db, date(2026, 8, 7)) is True


def test_is_trading_day_false_when_no_daily_price(db):
    db.add(DailyPrice(stock_id="2330", trade_date=date(2026, 8, 7), close_price=100.0))
    db.commit()
    assert is_trading_day(db, date(2026, 8, 9)) is False  # 週日，無資料


def test_is_trading_day_false_on_completely_empty_table(db):
    assert is_trading_day(db, date(2026, 8, 9)) is False


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_official_calendar_marks_weekday_holiday_and_next_open_day(db):
    payload = [
        {"Name": "中華民國開國紀念日", "Date": "1160101", "Description": "依規定放假1日。"},
        {"Name": "國曆新年開始交易日", "Date": "1160104", "Description": "國曆新年開始交易。"},
    ]

    def fake_get(url, **kwargs):
        assert "20270101" in url
        return _Response(payload)

    assert sync_calendar_year(db, 2027, http_get=fake_get) == 365
    assert get_calendar_status(db, date(2027, 1, 1)).status == STATUS_CLOSED
    assert get_calendar_status(db, date(2027, 1, 4)).status == STATUS_OPEN
    assert next_open_day(db, date(2027, 1, 1)) == date(2027, 1, 4)


def test_calendar_open_still_requires_observed_price_for_is_trading_day(db):
    payload = [
        {"Name": "國曆新年開始交易日", "Date": "1160104", "Description": "國曆新年開始交易。"},
    ]

    sync_calendar_year(db, 2027, http_get=lambda *args, **kwargs: _Response(payload))
    assert is_trading_day(db, date(2027, 1, 4)) is False
    db.add(DailyPrice(stock_id="2330", trade_date=date(2027, 1, 4), close_price=100.0))
    db.commit()
    assert is_trading_day(db, date(2027, 1, 4)) is True


def test_override_takes_precedence_for_late_closure_notice(db):
    payload = [
        {"Name": "國曆新年開始交易日", "Date": "1160104", "Description": "國曆新年開始交易。"},
    ]
    sync_calendar_year(db, 2027, http_get=lambda *args, **kwargs: _Response(payload))
    upsert_override(
        db,
        trade_date=date(2027, 1, 4),
        status=STATUS_CLOSED,
        reason="typhoon market closure",
        source="TWSE_OFFICIAL_ANNOUNCEMENT",
        source_url="https://example.test/notice",
    )
    assert get_calendar_status(db, date(2027, 1, 4)).status == STATUS_CLOSED
