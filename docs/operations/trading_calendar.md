# Taiwan trading calendar

The application uses three layers to decide whether a Taiwan cash-market date
should run:

1. `market_trading_calendar` stores the official annual TWSE schedule. The
   sync command reads the public TWSE holiday endpoint and materializes every
   date as `OPEN` or `CLOSED`, including weekends and make-up sessions.
2. `market_trading_calendar_overrides` records a late official closure/opening
   notice. Use `set_market_trading_calendar_override.py` with the announcement
   URL; the override wins over the annual baseline.
3. `daily_price` is an observed-data check. An `OPEN` calendar row without
   price data is not treated as a completed trading day, and a missing calendar
   row is `UNKNOWN`, never guessed as open or closed.

## Sync

```bash
python backend/sync_market_trading_calendar.py --year 2027
```

The daily workflows also run this command best-effort. A temporary outage of
the official calendar endpoint does not turn a known no-data day into a failed
workflow; execution fails closed when the requested date is still `UNKNOWN`.

## Late official notice

```bash
python backend/set_market_trading_calendar_override.py \
  2027-01-04 CLOSED \
  "TWSE temporary market closure" \
  --source TWSE_OFFICIAL_ANNOUNCEMENT \
  --source-url 'https://www.twse.com.tw/zh/announcement/announcement/list.html'
```

The override is audited in the database and can also represent an exceptional
make-up `OPEN` session.
