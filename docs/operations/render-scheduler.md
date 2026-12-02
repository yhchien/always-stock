# Render scheduler migration

The production clock is moving from GitHub Actions `schedule` events to three
Render Cron services. Render sends `workflow_dispatch` to GitHub, so the
existing workflow chain remains unchanged:

`Margin Trade Backfill -> Daily Signals -> Archive -> Shadow -> Telegram`

## Render services

Apply `infra/render/render-production-crons.yaml`, or create the three Cron
services manually:

| Service | UTC schedule | Taipei time | Workflow |
| --- | --- | --- | --- |
| scheduler-etl | `17 10 * * 1-5` | 18:17 Mon-Fri | `daily_etl_update.yml` |
| scheduler-margin | `30 14 * * *` | 22:30 daily | `margin_trade_backfill.yml` |
| scheduler-market-calendar | `30 22 * * 1-5` | 06:30 Tue-Sat | `market_calendar_daily.yml` |

Set `GITHUB_DISPATCH_TOKEN` on each service. The token needs Actions: read/write
permission for `yhchien/always-stock`. `GITHUB_REPOSITORY` and `GITHUB_REF` are
already included in the Blueprint.

## Cutover order

1. Create the three Render Cron services.
2. Manually trigger each service once and confirm the corresponding GitHub
   workflow starts with event `workflow_dispatch`.
3. Confirm one complete cycle: margin -> signals -> archive -> shadow ->
   Telegram.
4. Only then remove the `schedule` blocks from the three GitHub workflow files.

The dispatcher checks for an already queued or running manual run before it
dispatches again, so a Render retry does not create duplicate concurrent jobs.
