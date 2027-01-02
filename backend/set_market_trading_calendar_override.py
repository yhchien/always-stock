"""Set an audited OPEN/CLOSED override for a late official market notice."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, engine  # noqa: E402
from app.trading_calendar import (  # noqa: E402
    STATUS_CLOSED,
    STATUS_OPEN,
    ensure_trading_calendar_tables,
    upsert_override,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trade_date", type=date.fromisoformat)
    parser.add_argument("status", choices=[STATUS_OPEN, STATUS_CLOSED])
    parser.add_argument("reason")
    parser.add_argument("--source", default="manual_official_notice")
    parser.add_argument("--source-url")
    args = parser.parse_args(argv)

    ensure_trading_calendar_tables(engine)
    with SessionLocal() as db:
        upsert_override(
            db,
            trade_date=args.trade_date,
            status=args.status,
            reason=args.reason,
            source=args.source,
            source_url=args.source_url,
        )
    print(f"calendar override saved: {args.trade_date} {args.status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
