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

## Market-calendar factor fallbacks

The market-calendar forecast keeps TAIFEX as the primary source. If TAIFEX's
download endpoints return an error or a cached factor was missing at the first
fetch, the data collectors use these fallbacks:

- `TaiwanFuturesDaily` from FinMind for TX/MTX `after_market` OHLC and MTX
  general-session open interest.
- `TaiwanFuturesInstitutionalInvestors` from FinMind for MTX institutional
  long/short open interest.
- The official TAIFEX Taiwan VIX monthly file first, followed by the public
  daily mirror at `wenchiehlee-money/VIX` only for dates still missing.

Every fallback row records its actual source URL in `source_metadata`. The
forecast still fails closed when no source returns a complete, date-matched
factor; it never substitutes zero or a guessed value.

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
