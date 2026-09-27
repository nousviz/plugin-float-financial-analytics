"""
api/routes.py — HTTP routes for float-financial-analytics.

Mounted at /api/plugins/<slug>/* by the plugin loader. The Overview reads
its data through dashboard SQL, so the only routes here are health, the
two settings-tab actions, and nothing that writes to Float.

Reference: docs/03-data-and-routes.md
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from nousviz_sdk import get_pg_conn, log_event

_PLUGIN_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_PLUGIN_SRC) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_SRC))

import float_financial_analytics_store as st  # noqa: E402
from float_financial_analytics_client import FloatError  # noqa: E402


router = APIRouter()
PLUGIN_SLUG = "float-financial-analytics"
PLUGIN_VERSION = "0.1.0"   # bump alongside plugin.yaml version
BASE = f"/plugins/{PLUGIN_SLUG}"


def _require_analyst(request: Request) -> Any:
    identity = getattr(request.state, "user_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="Auth required")
    return identity


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _record_action_run(*, job_id: str, status: str, duration_ms: int, detail: dict[str, Any]) -> None:
    """Write a job_runs row so the `last_test_success` checklist predicate flips."""
    try:
        with get_pg_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO job_runs (job_id, status, source, started_at, completed_at, duration_ms, details)
                VALUES (%s, %s, 'manual', now(), now(), %s, %s::jsonb)
                """,
                (job_id, status, duration_ms, json.dumps(detail)),
            )
            conn.commit()
    except Exception as exc:
        log_event("warning", f"Failed to write job_runs row for {job_id}", detail={"error": str(exc)})


# ── Health ──────────────────────────────────────────────────────────────────


@router.get(f"{BASE}/health-check")
def health_check(_: Any = Depends(_require_analyst)) -> dict[str, Any]:
    try:
        with get_pg_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM float_card_transactions")
            (n,) = cur.fetchone()
        return {
            "plugin": PLUGIN_SLUG,
            "version": PLUGIN_VERSION,
            "ok": True,
            "card_transactions": n,
            "last_sync": st.get_state("last_sync"),
            "as_of": _now_iso(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Health check failed: {e.__class__.__name__}")


# ── Action: Test connection ─────────────────────────────────────────────────


@router.post(f"{BASE}/test-connection")
def test_connection(_: Any = Depends(_require_analyst)) -> dict[str, Any]:
    """GET /v1/accounts?page_size=1 with the saved token. FloatError messages
    are already token-scrubbed by the client."""
    started = time.monotonic()
    job_id = f"hook:{PLUGIN_SLUG}:test_connection"
    try:
        info = st.make_client().probe()
    except FloatError as e:
        duration_ms = int((time.monotonic() - started) * 1000)
        _record_action_run(job_id=job_id, status="error", duration_ms=duration_ms,
                           detail={"stage": "probe", "error": str(e), "status_code": e.status_code})
        log_event("error", "Float test connection failed", detail={"error": str(e)})
        return {"ok": False, "level": "error", "toast": str(e)[:200]}
    except Exception as e:
        duration_ms = int((time.monotonic() - started) * 1000)
        msg = f"{e.__class__.__name__}: {str(e)[:150]}"
        _record_action_run(job_id=job_id, status="error", duration_ms=duration_ms,
                           detail={"stage": "probe", "error": msg})
        return {"ok": False, "level": "error", "toast": f"Test connection failed: {msg}"}

    duration_ms = int((time.monotonic() - started) * 1000)
    _record_action_run(job_id=job_id, status="success", duration_ms=duration_ms,
                       detail={"stage": "probe", "ok": True, **info})
    n = info.get("accounts_visible")
    suffix = f" — {n} Float account(s) visible" if isinstance(n, int) else ""
    return {"ok": True, "level": "info", "toast": f"Connected to Float{suffix}", "duration_ms": duration_ms}


# ── Action: Run sync ────────────────────────────────────────────────────────


@router.post(f"{BASE}/sync-now")
def sync_now(_: Any = Depends(_require_analyst)) -> dict[str, Any]:
    """Queue a sync; the jobs-worker claims it (execution_mode: async)."""
    job_id = f"sync:{PLUGIN_SLUG}"
    try:
        with get_pg_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM job_runs
                    WHERE job_id = %s AND status IN ('queued', 'running', 'cancelling', 'paused')
                )
                """,
                (job_id,),
            )
            (active,) = cur.fetchone()
            if active:
                return {
                    "level": "warning",
                    "toast": "A sync is already running. Watch the Overview tab.",
                    "navigate": f"/plugin/{PLUGIN_SLUG}/overview",
                }
            cur.execute(
                """
                INSERT INTO job_runs (job_id, status, source, started_at, details)
                VALUES (%s, 'queued', 'manual', now(), %s::jsonb)
                RETURNING id
                """,
                (job_id, json.dumps({"via": "plugin_action"})),
            )
            row = cur.fetchone()
            if row is None:
                conn.rollback()
                raise RuntimeError("INSERT into job_runs returned no row")
            conn.commit()
        return {
            "level": "info",
            "toast": f"Sync queued (job #{row[0]}). The first run can take a few minutes.",
            "navigate": f"/plugin/{PLUGIN_SLUG}/overview",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not enqueue sync: {e}")
