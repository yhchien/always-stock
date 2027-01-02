"""Sync the official TWSE annual trading calendar into production/local DB.

The command is safe to run repeatedly.  It is best-effort by default so an
official endpoint outage cannot turn a known no-data day into a workflow
failure; callers still fail closed when a requested date is UNKNOWN.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, engine  # noqa: E402
from app.trading_calendar import (  # noqa: E402
    calendar_years_for,
    ensure_trading_calendar_tables,
    sync_calendar_years,
)

logger = logging.getLogger("sync_market_trading_calendar")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, action="append", help="calendar year to sync; repeatable")
    parser.add_argument("--date", type=date.fromisoformat, help="sync the date's year and following year")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    ensure_trading_calendar_tables(engine)
    years = set(args.year or [])
    if args.date is not None:
        years.update(calendar_years_for(args.date))
    if not years:
        today = date.today()
        years.update(calendar_years_for(today))

    with SessionLocal() as db:
        results = sync_calendar_years(db, years, best_effort=True)
    print({"requested_years": sorted(years), "synced_days": results})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
