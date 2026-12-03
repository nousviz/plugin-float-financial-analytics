"""
api/routes.py — HTTP routes for float-financial-analytics.

Mounted at /api/plugins/<slug>/* by the plugin loader. The Overview reads
its data through dashboard SQL; the Home tab (v0.2.0) reads through /home and
/transactions below. Besides those: health and the two settings-tab actions.
Nothing here writes to Float.

Reference: docs/03-data-and-routes.md
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from nousviz_sdk import get_pg_conn, log_event

_PLUGIN_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_PLUGIN_SRC) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_SRC))

import float_financial_analytics_export as X  # noqa: E402
import float_financial_analytics_home as H  # noqa: E402
import float_financial_analytics_store as st  # noqa: E402
from float_financial_analytics_client import FloatError  # noqa: E402


router = APIRouter()
PLUGIN_SLUG = "float-financial-analytics"
PLUGIN_VERSION = "0.4.0"   # bump alongside plugin.yaml version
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


# ── Home tab ─────────────────────────────────────────────────────────────────
# Read-only. The SQL lives in float_financial_analytics_home so a test can run
# it against a plain Postgres; these routes only run it and shape the answer.


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _rows(query: tuple[str, dict[str, Any]]) -> list[dict[str, Any]]:
    sql, params = query
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        names = [d[0] for d in cur.description]
        return [{k: _plain(v) for k, v in zip(names, row)} for row in cur.fetchall()]


def _one(query: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    rows = _rows(query)
    return rows[0] if rows else {}


@router.get(f"{BASE}/home")
def home(
    _: Any = Depends(_require_analyst),
    currency: str | None = Query(None, max_length=8),
) -> dict[str, Any]:
    """Everything the Home widget draws above the transaction list.

    The account cards cover every account. Every total is for ONE currency:
    the one asked for, or the one with the most card spend in the last 90
    days. Amounts are never added across currencies.
    """
    currencies = [r["currency"] for r in _rows(H.currencies_sql())]
    chosen = currency if currency in currencies else (currencies[0] if currencies else None)

    trends: dict[str, list[dict[str, Any]]] = {}
    for point in _rows(H.trend_sql()):
        trends.setdefault(point["account_id"], []).append({"day": point["day"], "value": point["balance"]})
    accounts = [
        {**a, "trend": trends.get(a["id"], []),
         "change_30d": (a["balance"] - a["balance_30d_ago"]) if a["balance"] is not None and a["balance_30d_ago"] is not None else None}
        for a in _rows(H.accounts_sql())
    ]
    out: dict[str, Any] = {
        "currencies": currencies, "currency": chosen, "accounts": accounts,
        "last_sync_at": _one(("SELECT MAX(synced_at) AS synced_at FROM float_accounts", {})).get("synced_at"),
        "data_as_of": _now_iso(),
    }
    if chosen is None:
        return {**out, "summary": None, "flow": [], "breakdowns": {}}
    out["summary"] = _one(H.summary_sql(chosen))
    out["flow"] = _rows(H.flow_sql(chosen))
    out["breakdowns"] = {by: _rows(H.breakdown_sql(chosen, by)) for by in H.BREAKDOWNS}
    return out


@router.get(f"{BASE}/transactions")
def transactions(
    _: Any = Depends(_require_analyst),
    currency: str = Query(..., max_length=8),
    q: str = Query("", max_length=200),
    kind: str = Query("", max_length=8),
    flags: str = Query("", max_length=80),
    days: int = Query(90, ge=0, le=3650),
    who: str = Query("", max_length=300),
    limit: int = Query(50, ge=1, le=H.MAX_LIMIT),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """One page of the transaction list for one currency, with totals for the whole match."""
    totals_sql, rows_sql, params = H.build_transactions_query(
        currency=currency, q=q, kind=kind, flags=[f for f in flags.split(",") if f in H.FLAGS],
        days=days, who=who, limit=limit, offset=offset,
    )
    totals = _one((totals_sql, params))
    return {
        "rows": _rows((rows_sql, params)),
        "total": int(totals.get("total") or 0),
        "net": totals.get("net") or 0,
        "card_spend": totals.get("card_spend") or 0,
        "currency": currency,
    }


@router.get(f"{BASE}/export")
def export_csv(
    identity: Any = Depends(_require_analyst),
    what: str = Query("transactions", max_length=20),
    currency: str = Query("", max_length=8),
    q: str = Query("", max_length=200),
    kind: str = Query("", max_length=8),
    flags: str = Query("", max_length=80),
    days: int = Query(90, ge=0, le=3650),
    who: str = Query("", max_length=300),
) -> Response:
    """One CSV file, as a download. See src/float_financial_analytics_export.py.

    `transactions` goes through the same filter as the list on Home, so the
    file holds exactly the rows the page counts. An empty currency means every
    currency. Behind the same sign-in check as the page, never cached.
    """
    if what not in X.EXPORTS:
        raise HTTPException(status_code=400, detail=f"Unknown export. Choose one of: {', '.join(X.EXPORTS)}")
    sql, params = X.build(
        what, currency=currency, q=q, kind=kind,
        flags=[f for f in flags.split(",") if f in H.FLAGS], days=days, who=who,
    )
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        header = [d[0] for d in cur.description]
        rows = cur.fetchall()
    cut = len(rows) > X.MAX_ROWS
    rows = rows[: X.MAX_ROWS]
    name = X.filename(what, currency, days, datetime.now(timezone.utc).date())
    # What left, and how much of it. Never the contents.
    who_asked = identity.get("email") if isinstance(identity, dict) else getattr(identity, "email", None)
    log_event("info", f"Float export: {what}, {len(rows)} rows", detail={
        "what": what, "rows": len(rows), "currency": currency or "all", "days": days,
        "filtered": bool(q or kind or flags or who), "cut_short": cut, "by": who_asked,
    })
    return Response(
        content=X.csv_text(header, rows).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
            "X-Export-Rows": str(len(rows)),
            "X-Export-Cut-Short": "1" if cut else "0",
        },
    )

