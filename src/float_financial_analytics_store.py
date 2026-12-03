"""
src/float_financial_analytics_store.py — settings, client factory, sync state
and Postgres writers for float-financial-analytics.

Table and column names are composed with psycopg2.sql.Identifier from the
fixed DATASETS catalogue and mapper keys, never from request input.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from psycopg2 import sql
from psycopg2.extras import execute_values

from nousviz_sdk import get_pg_conn, get_credential
from nousviz_sdk.settings import get_connection_field

# src/ on sys.path so the sibling modules import however this file was loaded.
# The sync script and the routes add it before importing this module, so the
# installed plugin never needed it; tooling that imports
# `src.float_financial_analytics_store` directly (the kit's smoke test) did.
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import float_financial_analytics_mappers as mp  # noqa: E402
from float_financial_analytics_client import FloatClient  # noqa: E402


PLUGIN_SLUG = "float-financial-analytics"


# Transactional datasets: windowed by created_at. Order = sync order.
# (key, API path, table, mapper)
TRANSACTIONAL: list[tuple[str, str, str, Callable[[dict[str, Any]], dict[str, Any]]]] = [
    ("card_transactions", "/v1/card-transactions", "float_card_transactions", mp.card_transaction),
    ("account_transactions", "/v1/account-transactions", "float_account_transactions", mp.account_transaction),
    ("bills", "/v1/bills", "float_bills", mp.bill),
    ("payments", "/v1/payments", "float_payments", mp.payment),
    ("reimbursements", "/v1/reimbursements", "float_reimbursements", mp.reimbursement),
]

# Reference datasets: small, fully re-read every sync.
REFERENCE: list[tuple[str, str, str, Callable[[dict[str, Any]], dict[str, Any]]]] = [
    ("accounts", "/v1/accounts", "float_accounts", mp.account),
    ("cards", "/v1/cards", "float_cards", mp.card),
    ("users", "/v1/users", "float_users", mp.user),
    ("teams", "/v1/teams", "float_teams", mp.team),
    ("vendors", "/v1/vendors", "float_vendors", mp.vendor),
]


# ── Settings ─────────────────────────────────────────────────────────────────


def _int_field(name: str, default: int, lo: int, hi: int) -> int:
    raw = get_connection_field(PLUGIN_SLUG, name)
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        value = default
    return max(lo, min(hi, value))


def load_settings() -> dict[str, Any]:
    return {
        "history_days": _int_field("history_days", 730, 1, 3650),
        "resync_days": _int_field("resync_days", 60, 1, 365),
    }


def make_client() -> FloatClient:
    return FloatClient(get_credential(PLUGIN_SLUG, "api_token") or "")


# ── Time helpers ─────────────────────────────────────────────────────────────


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def days_ago(n: int, now: datetime | None = None) -> datetime:
    return (now or utc_now()) - timedelta(days=n)


# ── Sync state ───────────────────────────────────────────────────────────────


def get_state(key: str) -> Any:
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT value FROM float_sync_state WHERE key = %s", (key,))
        row = cur.fetchone()
    if not row:
        return None
    value = row[0]
    # psycopg2 normally decodes JSONB already; only a driver without the
    # json typecaster hands back text.
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def set_state(key: str, value: Any) -> None:
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO float_sync_state (key, value, updated_at)
            VALUES (%s, %s::jsonb, now())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
            """,
            (key, json.dumps(value, default=str)),
        )
        conn.commit()


# ── Writers ──────────────────────────────────────────────────────────────────


def upsert(table: str, rows: list[dict[str, Any]], pk: tuple[str, ...] = ("id",)) -> int:
    """Idempotent upsert of mapper rows. Rows without every PK value are skipped."""
    # Last one wins on a repeated key: ON CONFLICT can't touch a row twice
    # in one statement.
    by_key = {tuple(r[k] for k in pk): r for r in rows if all(r.get(k) for k in pk)}
    rows = list(by_key.values())
    if not rows:
        return 0
    cols = list(rows[0].keys())
    updates = [c for c in cols if c not in pk]
    # Plain VALUES (not INSERT … SELECT) so Postgres coerces ISO strings to
    # the target column types.
    template = "(" + ", ".join("%s::jsonb" if c == "raw" else "%s" for c in cols) + ", now())"
    query = sql.SQL(
        "INSERT INTO {table} ({cols}, synced_at) VALUES %s "
        "ON CONFLICT ({pk}) DO UPDATE SET {sets}, synced_at = now()"
    ).format(
        table=sql.Identifier(table),
        cols=sql.SQL(", ").join(map(sql.Identifier, cols)),
        pk=sql.SQL(", ").join(map(sql.Identifier, pk)),
        sets=sql.SQL(", ").join(
            sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in updates
        ),
    )
    with get_pg_conn() as conn:
        cur = conn.cursor()
        execute_values(
            cur,
            query.as_string(conn),
            [tuple(r[c] for c in cols) for r in rows],
            template=template,
            page_size=500,
        )
        conn.commit()
    return len(rows)


def snapshot_balances() -> int:
    """Copy today's account balances into float_account_balance_daily."""
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO float_account_balance_daily
                (account_id, snapshot_date, currency, balance_minor, balance, synced_at)
            SELECT id, (now() AT TIME ZONE 'UTC')::date, currency, balance_minor, balance, now()
            FROM float_accounts
            ON CONFLICT (account_id, snapshot_date) DO UPDATE SET
                currency = EXCLUDED.currency,
                balance_minor = EXCLUDED.balance_minor,
                balance = EXCLUDED.balance,
                synced_at = now()
            """
        )
        n = cur.rowcount
        conn.commit()
    return n
