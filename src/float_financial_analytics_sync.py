"""
src/float_financial_analytics_sync.py — Sync script for float-financial-analytics.

One run:
  1. Reference data (accounts, cards, users, teams, vendors) — full re-read,
     then today's account balances are snapshotted.
  2. Transactional data (card + account transactions, bills, payments,
     reimbursements), windowed on created_at:
       - first run, or `history_days` raised since: from now - history_days
       - otherwise: from now - resync_days, so review / export / payment
         status changes on recent rows are picked up (Float's API can only
         filter on created_at, not updated_at).

A dataset that fails (e.g. the token can't see bills) is recorded and the
rest carry on; the run only fails if every dataset failed.

Read-only: only GETs are issued. Reference: docs/06-sync-and-jobs.md.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from nousviz_sdk.sync import BaseSyncScript
from nousviz_sdk.jobs import heartbeat, check_cancelled
from nousviz_sdk import log_event

import float_financial_analytics_store as st  # noqa: E402
from float_financial_analytics_client import FloatClient, FloatError  # noqa: E402


class FloatFinancialAnalyticsSync(BaseSyncScript):
    plugin_id = st.PLUGIN_SLUG
    _cancelled = False

    def run(self, since: datetime | None = None) -> dict[str, Any]:
        settings = st.load_settings()
        client = st.make_client()
        now = st.utc_now()
        until = st.iso(now)

        counts: dict[str, int] = {}
        errors: dict[str, str] = {}
        windows: dict[str, str] = {}

        # 1. Reference data
        for key, path, table, mapper in st.REFERENCE:
            if check_cancelled():
                return self._finish(counts, errors, windows, cancelled=True)
            heartbeat(progress={"phase": key})
            try:
                counts[key] = self._pull(client, key, path, table, mapper)
            except FloatError as e:
                errors[key] = str(e)
            if self._cancelled:
                return self._finish(counts, errors, windows, cancelled=True)
        if "accounts" not in errors:
            counts["balance_snapshots"] = st.snapshot_balances()

        # 2. Transactional data
        wanted_start = st.days_ago(settings["history_days"], now)
        for key, path, table, mapper in st.TRANSACTIONAL:
            if check_cancelled():
                return self._finish(counts, errors, windows, cancelled=True)
            state_key = f"history_start:{key}"
            covered = (st.get_state(state_key) or {}).get("start")
            covered_dt = datetime.fromisoformat(covered.replace("Z", "+00:00")) if covered else None
            backfill = covered_dt is None or wanted_start < covered_dt
            start = wanted_start if backfill else st.days_ago(settings["resync_days"], now)
            windows[key] = f"{st.iso(start)} .. {until}" + (" (backfill)" if backfill else "")
            heartbeat(progress={"phase": key, "window": windows[key]})
            try:
                counts[key] = self._pull(client, key, path, table, mapper, st.iso(start), until)
            except FloatError as e:
                errors[key] = str(e)
                continue
            if self._cancelled:
                # A partial backfill must not be recorded as covered.
                return self._finish(counts, errors, windows, cancelled=True)
            if backfill:
                st.set_state(state_key, {"start": st.iso(start)})

        total_sets = len(st.REFERENCE) + len(st.TRANSACTIONAL)
        if len(errors) == total_sets:
            raise RuntimeError("Every Float dataset failed. First error: " + next(iter(errors.values())))
        return self._finish(counts, errors, windows)

    def _pull(
        self,
        client: FloatClient,
        key: str,
        path: str,
        table: str,
        mapper: Any,
        created_gte: str | None = None,
        created_lte: str | None = None,
    ) -> int:
        written = 0
        for page in client.iter_list(path, created_gte=created_gte, created_lte=created_lte):
            written += st.upsert(table, [mapper(r) for r in page])
            heartbeat(progress={"phase": key, "rows_written": written})
            if check_cancelled():
                self._cancelled = True
                break
        return written

    def _finish(
        self,
        counts: dict[str, int],
        errors: dict[str, str],
        windows: dict[str, str],
        cancelled: bool = False,
    ) -> dict[str, Any]:
        rows = sum(v for k, v in counts.items() if k != "balance_snapshots")
        result: dict[str, Any] = {
            "rows_synced": rows,
            "counts": counts,
            "windows": windows,
            "errors": errors,
        }
        if cancelled:
            result["cancelled"] = True
        st.set_state("last_sync", {"at": st.iso(st.utc_now()), **result})
        if errors:
            log_event("warning", f"Float sync finished with {len(errors)} dataset error(s)", detail={"errors": errors})
        else:
            log_event("info", f"Float sync complete: {rows} rows", detail={"counts": counts})
        return result


if __name__ == "__main__":
    FloatFinancialAnalyticsSync().main()
