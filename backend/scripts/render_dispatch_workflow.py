#!/usr/bin/env python3
"""Dispatch a GitHub Actions workflow from a Render Cron Job.

Render is used as the reliable clock; GitHub Actions remains the execution
environment and keeps the existing workflow_run chain.  The dispatcher is
intentionally stdlib-only so the Render cron service can start quickly.

Examples (all schedules are UTC in Render):

    python scripts/render_dispatch_workflow.py --workflow daily_etl_update.yml
    python scripts/render_dispatch_workflow.py --workflow margin_trade_backfill.yml
    python scripts/render_dispatch_workflow.py --workflow market_calendar_daily.yml

Required environment variables:
    GITHUB_DISPATCH_TOKEN  Fine-grained token with Actions: write permission
    GITHUB_REPOSITORY      e.g. yhchien/always-stock
    GITHUB_REF             default: main
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


LOGGER = logging.getLogger("render_dispatch_workflow")
TAIPEI_TZ = ZoneInfo("Asia/Taipei")
DEFAULT_REPOSITORY = "yhchien/always-stock"
DEFAULT_REF = "main"
GITHUB_API = "https://api.github.com"


def _taipei_today() -> date:
    from datetime import datetime

    return datetime.now(TAIPEI_TZ).date()


def market_calendar_target(today: date) -> date:
    """Return the next Taiwan session represented by the 06:30 run.

    The Saturday morning run uses Friday night data and forecasts Monday.
    Sunday is not scheduled by the Render cron expression.
    """

    if today.weekday() == 5:  # Saturday
        return today + timedelta(days=2)
    return today


def build_inputs(workflow: str, target_date: date | None) -> dict[str, str]:
    """Build workflow_dispatch inputs for one of the production workflows."""

    if workflow == "daily_etl_update.yml":
        return {"target_date": (target_date or _taipei_today()).isoformat()}
    if workflow == "market_calendar_daily.yml":
        return {
            "target_date": (
                target_date or market_calendar_target(_taipei_today())
            ).isoformat()
        }
    if workflow == "margin_trade_backfill.yml":
        return {}
    raise ValueError(f"Unsupported scheduled workflow: {workflow}")


def _headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "always-stock-render-scheduler",
    }


def _request_json(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, Any]:
    body = None
    request_headers = _headers(token)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else None
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = raw
        return exc.code, detail
    except URLError as exc:
        raise RuntimeError(f"GitHub API request failed: {exc.reason}") from exc


def _active_recent_run(
    repository: str,
    workflow: str,
    ref: str,
    token: str,
) -> dict[str, Any] | None:
    """Avoid duplicate dispatches if Render retries a cron invocation."""

    query = urlencode({"event": "workflow_dispatch", "branch": ref, "per_page": 20})
    url = f"{GITHUB_API}/repos/{repository}/actions/workflows/{workflow}/runs?{query}"
    status, payload = _request_json("GET", url, token)
    if status != 200 or not isinstance(payload, dict):
        raise RuntimeError(f"Could not inspect existing workflow runs: HTTP {status} {payload}")
    for run in payload.get("workflow_runs", []):
        if run.get("status") in {"queued", "in_progress"}:
            return run
    return None


def dispatch_workflow(
    *,
    repository: str,
    workflow: str,
    ref: str,
    token: str,
    inputs: dict[str, str],
    force: bool = False,
) -> int:
    if not force:
        active = _active_recent_run(repository, workflow, ref, token)
        if active:
            LOGGER.info(
                "skip duplicate dispatch: workflow=%s run=%s status=%s",
                workflow,
                active.get("id"),
                active.get("status"),
            )
            return 0

    url = f"{GITHUB_API}/repos/{repository}/actions/workflows/{workflow}/dispatches"
    status, payload = _request_json(
        "POST",
        url,
        token,
        {"ref": ref, "inputs": inputs},
    )
    if status != 204:
        LOGGER.error("workflow dispatch failed: HTTP %s %s", status, payload)
        return 1
    LOGGER.info(
        "workflow dispatched: repository=%s workflow=%s ref=%s inputs=%s",
        repository,
        workflow,
        ref,
        inputs,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--target-date", type=date.fromisoformat)
    parser.add_argument("--repository", default=os.getenv("GITHUB_REPOSITORY", DEFAULT_REPOSITORY))
    parser.add_argument("--ref", default=os.getenv("GITHUB_REF", DEFAULT_REF))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    token = os.getenv("GITHUB_DISPATCH_TOKEN", "").strip()
    if not token:
        LOGGER.error("GITHUB_DISPATCH_TOKEN is not configured")
        return 2

    try:
        inputs = build_inputs(args.workflow, args.target_date)
        return dispatch_workflow(
            repository=args.repository,
            workflow=args.workflow,
            ref=args.ref,
            token=token,
            inputs=inputs,
            force=args.force,
        )
    except (ValueError, RuntimeError) as exc:
        LOGGER.error("Render scheduler failed: %s", exc)
        return 1


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    raise SystemExit(main())
