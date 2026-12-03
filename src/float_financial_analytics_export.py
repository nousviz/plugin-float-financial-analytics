"""
src/float_financial_analytics_export.py — CSV exports (v0.4.0).

SQL builders and the CSV writer. Nothing here imports the SDK or opens a
connection: `build(...)` returns (sql, params) for the route to run, which is
what lets tests/test_export.py run every export against a plain Postgres.

FOUR FILES
----------
transactions    the Home tab's list, through the same filter the page uses
                (float_financial_analytics_home.filtered), so a file holds
                exactly the rows the screen counts. One row per movement: a
                card payment appears once although Float lists it twice.
bills           one row per bill, with what has been paid on it so far
payments        one row per payment on a bill, a reimbursement or a direct
                payment, with who it was for
reimbursements  one row per reimbursement report

WHAT A ROW LOOKS LIKE
---------------------
Dates are ISO (2026-03-14) in UTC. Amounts are plain decimals with a dot.
In the transactions file the amount is SIGNED: money in is positive, money
out is negative, and the two halves of a conversion carry opposite signs in
their own currencies. Every row names its currency, because a file may hold
several and Float gives no exchange rates: total per currency, never across.

SPREADSHEET SAFETY
------------------
A text cell that starts with = + - or @ is run as a formula when the file is
opened in Excel or Google Sheets, and a merchant name, a memo or a title is
text that somebody else typed. `safe_text` writes such a cell with a leading
apostrophe, which spreadsheets show as plain text. Numbers are written by
this module, never taken from text, so a negative amount stays a number.

The first column of the header row is preceded by a UTF-8 byte-order mark,
which is what makes Excel read accented names correctly. Lines end in CRLF
(RFC 4180).
"""

from __future__ import annotations

import csv
import io
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

# The sibling module is imported by its bare name, as the routes and the sync
# script import it. Make that work when this file is loaded on its own too.
_SRC = str(Path(__file__).resolve().parent)
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

import float_financial_analytics_home as H  # noqa: E402

EXPORTS = ("transactions", "bills", "payments", "reimbursements")
MAX_ROWS = 100_000
BOM = "﻿"
_RISKY = ("=", "+", "-", "@", "\t", "\r")

# Float's own status words, shown the way the page shows them.
_WORDS = "initcap(replace(lower({0}), '_', ' '))"
_STAGE = ("CASE {0} WHEN 'IN_REVIEW' THEN 'In review' WHEN 'READY_TO_EXPORT' THEN 'Ready to export' "
          "WHEN 'EXPORTED' THEN 'Exported' END")
_DAY = "to_char({0} AT TIME ZONE 'UTC', 'YYYY-MM-DD')"


def safe_text(value: str) -> str:
    """A text cell that a spreadsheet will not run as a formula."""
    return "'" + value if value.startswith(_RISKY) else value


def amount_text(value: Decimal) -> str:
    """A plain decimal: two places, or more when the currency has more."""
    places = max(2, -int(value.normalize().as_tuple().exponent))
    return f"{value:.{min(places, 4)}f}"


def cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Decimal):
        return amount_text(value)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return safe_text(" ".join(str(value).split()))   # one line per cell


def csv_text(header: list[str], rows: Iterable[Iterable[Any]]) -> str:
    """The whole file as text: BOM, header row, one line per row, CRLF."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(header)
    for row in rows:
        writer.writerow([cell(v) for v in row])
    return BOM + out.getvalue()


def filename(what: str, currency: str, days: int, today: date) -> str:
    """float-transactions-CAD-90d-2026-03-14.csv. Only letters, digits, dots and dashes."""
    span = f"{int(days)}d" if days and int(days) > 0 else "all"
    cur = "".join(ch for ch in (currency or "").upper() if ch.isalnum())[:8] or "all-currencies"
    return f"float-{what}-{cur}-{span}-{today.isoformat()}.csv"


def _period(column: str, days: int, params: dict[str, Any]) -> str:
    if days and int(days) > 0:
        params["days"] = int(days)
        return f"{column} >= now() - make_interval(days => %(days)s)"
    return "true"


def _period_days(column: str, days: int, params: dict[str, Any]) -> str:
    """The same period for a column that holds a day, not a moment: whole days, today included."""
    if days and int(days) > 0:
        params["days"] = int(days)
        return f"{column} >= (now() AT TIME ZONE 'UTC')::date - %(days)s"
    return "true"


def _currency(column: str, currency: str, params: dict[str, Any]) -> str:
    if currency:
        params["currency"] = currency
        return f"{column} = %(currency)s"
    return "true"


def _transactions(currency: str, q: str, kind: str, flags: list[str] | None, days: int, who: str) -> tuple[str, dict[str, Any]]:
    base, params = H.filtered(currency=currency, q=q, kind=kind, flags=flags, days=days, who=who)
    # GL codes sit on the lines of a card payment (inside the stored record)
    # and on the ledger entry itself.
    return base + f"""
    SELECT {_DAY.format('f.at')}                                    AS "Date",
           to_char(f.at AT TIME ZONE 'UTC', 'HH24:MI')              AS "Time (UTC)",
           f.what                                                   AS "Type",
           f.who                                                    AS "Description",
           f.category                                               AS "Category",
           f.card_name                                              AS "Card",
           f.person                                                 AS "Person",
           f.team                                                   AS "Team",
           f.currency                                               AS "Currency",
           CASE WHEN f.kind = 'in' OR (f.kind = 'fx' AND f.fx_in) THEN f.amount ELSE -f.amount END AS "Amount",
           f.foreign_currency                                       AS "Charged in",
           f.foreign_amount                                         AS "Charged amount",
           CASE WHEN c.id IS NOT NULL THEN f.receipt_count END      AS "Receipts",
           {_STAGE.format('f.accounting_stage')}                    AS "Accounting stage",
           {_WORDS.format('f.review_status')}                       AS "Review",
           v.name                                                   AS "Vendor",
           COALESCE((SELECT string_agg(DISTINCT l->'gl_code'->>'external_id', '; ')
                       FROM jsonb_array_elements(CASE WHEN jsonb_typeof(c.raw->'lines') = 'array'
                                                      THEN c.raw->'lines' ELSE '[]'::jsonb END) l),
                    a.gl_code_external_id)                          AS "GL code",
           CASE f.account_type WHEN 'CREDIT' THEN 'Credit account' WHEN 'DEBIT' THEN 'Cash account' END AS "Account",
           f.link                                                   AS "Link",
           f.id                                                     AS "Float ID"
      FROM f
 LEFT JOIN float_card_transactions c ON f.id = 'card:' || c.id
 LEFT JOIN float_vendors v ON v.id = c.vendor_id
 LEFT JOIN float_account_transactions a ON f.id = 'acct:' || a.id
  ORDER BY f.at DESC NULLS LAST, f.id
     LIMIT %(max_rows)s
    """, params


def _bills(currency: str, days: int) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {}
    where = [_period_days("COALESCE(b.invoice_date, (b.created_at AT TIME ZONE 'UTC')::date)", days, params), _currency("b.currency", currency, params)]
    return f"""
    SELECT to_char(b.invoice_date, 'YYYY-MM-DD')        AS "Invoice date",
           to_char(b.due_date, 'YYYY-MM-DD')            AS "Due date",
           b.payee_name                                 AS "Payee",
           b.invoice_number                             AS "Invoice number",
           b.memo                                       AS "Memo",
           {_WORDS.format('b.status')}                  AS "Status",
           b.currency                                   AS "Currency",
           b.amount                                     AS "Amount",
           -- Money that has left for this bill, or was recorded as paid outside Float.
           (SELECT COALESCE(SUM(p.amount), 0) FROM float_payments p
             WHERE p.resource_type = 'BILL' AND p.resource_id = b.id
               AND p.status IN ('FUNDS_WITHDRAWN', 'SENT', 'MARKED_AS_PAID')) AS "Paid so far",
           b.payment_terms                              AS "Payment terms",
           b.funding_source_name                        AS "Paid from",
           {_WORDS.format('b.export_status')}           AS "Export status",
           b.creator_email                              AS "Entered by",
           {_DAY.format('b.created_at')}                AS "Entered on",
           b.id                                         AS "Float ID"
      FROM float_bills b
     WHERE {' AND '.join(where)}
  ORDER BY COALESCE(b.invoice_date, (b.created_at AT TIME ZONE 'UTC')::date) DESC NULLS LAST, b.id
     LIMIT %(max_rows)s
    """, params


def _payments(currency: str, days: int) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {}
    where = [_period_days("p.payment_date", days, params), _currency("p.currency", currency, params)]
    return f"""
    SELECT to_char(p.payment_date, 'YYYY-MM-DD')        AS "Date",
           {_WORDS.format('p.status')}                  AS "Status",
           CASE p.resource_type WHEN 'BILL' THEN 'Bill' WHEN 'EXPENSE_REPORT' THEN 'Reimbursement'
                                WHEN 'DIRECT_PAYMENT' THEN 'Direct payment' ELSE p.resource_type END AS "For",
           COALESCE(b.payee_name, r.requester_email)    AS "Paid to",
           COALESCE(b.invoice_number, r.title)          AS "Invoice or report",
           p.currency                                   AS "Currency",
           p.amount                                     AS "Amount",
           p.failure_reason                             AS "Failure reason",
           p.funding_source_name                        AS "Paid from",
           p.id                                         AS "Float ID",
           p.resource_id                                AS "Bill or report ID"
      FROM float_payments p
 LEFT JOIN float_bills b ON p.resource_type = 'BILL' AND b.id = p.resource_id
 LEFT JOIN float_reimbursements r ON p.resource_type = 'EXPENSE_REPORT' AND r.id = p.resource_id
     WHERE {' AND '.join(where)}
  ORDER BY p.payment_date DESC NULLS LAST, p.id
     LIMIT %(max_rows)s
    """, params


def _reimbursements(currency: str, days: int) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {}
    where = [_period("r.created_at", days, params), _currency("r.currency", currency, params)]
    return f"""
    SELECT {_DAY.format('r.created_at')}                AS "Submitted",
           r.title                                      AS "Title",
           r.requester_email                            AS "Requested by",
           r.team_name                                  AS "Team",
           {_WORDS.format('r.approval_state')}          AS "Approval",
           {_WORDS.format('r.payment_status')}          AS "Payment",
           r.marked_as_paid                             AS "Marked as paid",
           r.currency                                   AS "Currency",
           r.amount                                     AS "Amount",
           r.expense_count                              AS "Expenses",
           {_DAY.format('r.approved_at')}               AS "Approved on",
           {_WORDS.format('r.export_status')}           AS "Export status",
           r.id                                         AS "Float ID"
      FROM float_reimbursements r
     WHERE {' AND '.join(where)}
  ORDER BY r.created_at DESC NULLS LAST, r.id
     LIMIT %(max_rows)s
    """, params


def build(
    what: str,
    *,
    currency: str = "",
    q: str = "",
    kind: str = "",
    flags: list[str] | None = None,
    days: int = 90,
    who: str = "",
    max_rows: int = MAX_ROWS,
) -> tuple[str, dict[str, Any]]:
    """(sql, params) for one export. The search, type and filter buttons apply
    to `transactions` only; the period and the currency apply to all four.

    One row more than `max_rows` is asked for, so the caller can tell a file
    that was cut short from one that happens to have exactly that many rows.
    """
    if what == "transactions":
        sql, params = _transactions(currency, q, kind, flags, days, who)
    elif what == "bills":
        sql, params = _bills(currency, days)
    elif what == "payments":
        sql, params = _payments(currency, days)
    elif what == "reimbursements":
        sql, params = _reimbursements(currency, days)
    else:
        raise ValueError(f"unknown export: {what}")
    return sql, {**params, "max_rows": int(max_rows) + 1}
