"""Shared Taiwan cash-market calendar service.

The official annual TWSE schedule is the baseline for future dates. Actual
``daily_price`` rows remain a separate observed-data check, and audited
overrides handle late closure/opening announcements. A missing calendar row
is ``UNKNOWN`` rather than an inferred open or closed day.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

import requests
from sqlalchemy.orm import Session

from app.database import Base
from app.models import DailyPrice, MarketTradingCalendar, MarketTradingCalendarOverride

logger = logging.getLogger(__name__)

MARKET = "TW_STOCK"
STATUS_OPEN = "OPEN"
STATUS_CLOSED = "CLOSED"
STATUS_UNKNOWN = "UNKNOWN"
TWSE_HOLIDAY_API = "https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule"
TWSE_HOLIDAY_SOURCE = "TWSE_OFFICIAL_ANNUAL"
CALENDAR_SOURCE_VERSION = "twse_holiday_schedule_v1"


@dataclass(frozen=True)
class CalendarStatus:
    trade_date: date
    status: str
    reason: Optional[str]
    source: Optional[str]
    has_observed_price: bool


def ensure_trading_calendar_tables(engine) -> None:
    """Create the additive calendar tables when the app or a CLI starts."""

    Base.metadata.create_all(
        bind=engine,
        tables=[MarketTradingCalendar.__table__, MarketTradingCalendarOverride.__table__],
    )


def _parse_date(value: Any) -> date:
    text = str(value or "").strip()
    if len(text) == 8 and text.isdigit():
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    if len(text) == 7 and text.isdigit():
        return date(int(text[:3]) + 1911, int(text[3:5]), int(text[5:7]))
    return date.fromisoformat(text[:10])


def _official_rows(payload: Any) -> list[dict[str, str]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        return [
            {
                "Name": row[1] if len(row) > 1 else "",
                "Date": row[0] if row else "",
                "Description": row[2] if len(row) > 2 else "",
            }
            for row in payload["data"]
            if isinstance(row, list) and len(row) >= 2
        ]
    raise ValueError("TWSE holiday schedule response has an unsupported shape")


def _fetch_twse_year(year: int, *, http_get=requests.get) -> tuple[list[dict[str, str]], str]:
    url = f"{TWSE_HOLIDAY_API}?date={year}0101&response=json"
    response = http_get(
        url,
        timeout=20,
        headers={"User-Agent": "always-stock-trading-calendar/1.0"},
    )
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, dict) and payload.get("stat") not in {None, "ok"}:
        raise RuntimeError(f"TWSE holiday schedule returned stat={payload.get('stat')}")
    rows = _official_rows(payload)
    if not rows:
        raise RuntimeError(f"TWSE holiday schedule returned no rows for {year}")
    return rows, url


def _classify_official_row(row: dict[str, str]) -> tuple[date, str, str]:
    trade_date = _parse_date(row.get("Date"))
    name = str(row.get("Name") or "").strip()
    description = str(row.get("Description") or "").strip()
    text = f"{name} {description}"

    # Check explicit open-session wording before holiday words because
    # "農曆春節前最後交易日" contains holiday terminology too.
    if any(marker in text for marker in ("開始交易", "最後交易日", "補行交易")):
        return trade_date, STATUS_OPEN, name or "official open session"
    return trade_date, STATUS_CLOSED, name or description or "official closed session"


def sync_calendar_year(db: Session, year: int, *, http_get=requests.get) -> int:
    """Upsert every date in one official TWSE calendar year."""

    official_rows, source_url = _fetch_twse_year(year, http_get=http_get)
    classified = {
        trade_date: (status, reason)
        for trade_date, status, reason in map(_classify_official_row, official_rows)
        if trade_date.year == year
    }
    now = datetime.utcnow()
    count = 0
    current = date(year, 1, 1)
    last = date(year, 12, 31)
    while current <= last:
        if current in classified:
            status, reason = classified[current]
            source = TWSE_HOLIDAY_SOURCE
        elif current.weekday() < 5:
            status, reason, source = STATUS_OPEN, "regular weekday", "WEEKDAY_BASELINE"
        else:
            status, reason, source = STATUS_CLOSED, "weekend", "WEEKEND_BASELINE"

        row = (
            db.query(MarketTradingCalendar)
            .filter(
                MarketTradingCalendar.market == MARKET,
                MarketTradingCalendar.trade_date == current,
            )
            .one_or_none()
        )
        if row is None:
            row = MarketTradingCalendar(market=MARKET, trade_date=current)
            db.add(row)
        row.status = status
        row.reason = reason
        row.source = source
        row.source_url = source_url
        row.source_version = CALENDAR_SOURCE_VERSION
        row.observed_at = now
        row.updated_at = now
        count += 1
        current += timedelta(days=1)

    db.commit()
    return count


def sync_calendar_years(db: Session, years: Iterable[int], *, best_effort: bool = True) -> dict[int, int]:
    results: dict[int, int] = {}
    for year in sorted(set(int(value) for value in years)):
        try:
            results[year] = sync_calendar_year(db, year)
        except Exception:
            db.rollback()
            if not best_effort:
                raise
            logger.warning("Unable to sync TWSE trading calendar year=%s; keeping existing rows", year)
    return results


def calendar_years_for(target_date: date) -> set[int]:
    """Return the year to sync, plus next year near the annual rollover."""

    years = {target_date.year}
    if target_date.month >= 10:
        years.add(target_date.year + 1)
    return years


def upsert_override(
    db: Session,
    *,
    trade_date: date,
    status: str,
    reason: str,
    source: str,
    source_url: Optional[str] = None,
) -> MarketTradingCalendarOverride:
    if status not in {STATUS_OPEN, STATUS_CLOSED}:
        raise ValueError("calendar override status must be OPEN or CLOSED")
    row = (
        db.query(MarketTradingCalendarOverride)
        .filter(
            MarketTradingCalendarOverride.market == MARKET,
            MarketTradingCalendarOverride.trade_date == trade_date,
        )
        .one_or_none()
    )
    if row is None:
        row = MarketTradingCalendarOverride(market=MARKET, trade_date=trade_date)
        db.add(row)
    row.status = status
    row.reason = reason
    row.source = source
    row.source_url = source_url
    row.updated_at = datetime.utcnow()
    db.commit()
    return row


def get_calendar_status(db: Session, target_date: date) -> CalendarStatus:
    override = (
        db.query(MarketTradingCalendarOverride)
        .filter(
            MarketTradingCalendarOverride.market == MARKET,
            MarketTradingCalendarOverride.trade_date == target_date,
        )
        .one_or_none()
    )
    row = override or (
        db.query(MarketTradingCalendar)
        .filter(
            MarketTradingCalendar.market == MARKET,
            MarketTradingCalendar.trade_date == target_date,
        )
        .one_or_none()
    )
    has_price = (
        db.query(DailyPrice.id)
        .filter(DailyPrice.trade_date == target_date)
        .first()
        is not None
    )
    if row is not None:
        return CalendarStatus(
            trade_date=target_date,
            status=row.status,
            reason=row.reason,
            source=row.source,
            has_observed_price=has_price,
        )
    if has_price:
        return CalendarStatus(
            trade_date=target_date,
            status=STATUS_OPEN,
            reason="observed daily_price data",
            source="DAILY_PRICE_OBSERVED",
            has_observed_price=True,
        )
    return CalendarStatus(
        trade_date=target_date,
        status=STATUS_UNKNOWN,
        reason="no calendar row and no observed daily_price data",
        source=None,
        has_observed_price=False,
    )


def is_trading_day(db: Session, target_date: date) -> bool:
    """Return true only when the calendar is OPEN and price data exists."""

    status = get_calendar_status(db, target_date)
    return status.status == STATUS_OPEN and status.has_observed_price


def next_open_day(
    db: Session,
    start_date: date,
    *,
    include_start: bool = True,
    max_days: int = 370,
) -> Optional[date]:
    """Resolve the next explicitly OPEN session; UNKNOWN fails closed."""

    current = start_date if include_start else start_date + timedelta(days=1)
    for _ in range(max_days + 1):
        status = get_calendar_status(db, current)
        if status.status == STATUS_OPEN:
            return current
        if status.status == STATUS_UNKNOWN:
            return None
        current += timedelta(days=1)
    return None
