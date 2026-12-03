"""
src/float_financial_analytics_home.py — SQL for the Home tab (v0.2.0).

SQL builders only. Nothing here imports the SDK or opens a connection: each
function returns (sql, params) for the route to run, which is what lets
tests/test_home_sql.py run every query against a plain Postgres.

ONE LIST FROM TWO TABLES
------------------------
Float reports a card payment twice: as a row in float_card_transactions
(with the merchant, card, person, receipt and review fields) and as a
CAPTURE or REFUND row in float_account_transactions (the ledger, with almost
none of that). `MOVEMENTS` below takes card payments from the card table and
everything else from the ledger, so a payment is one row and no total counts
it twice.

kind    what it is                                   counts as
------  -------------------------------------------  ---------------------
card    a card payment (CAPTURE)                     money out
in      a card refund, or a ledger entry above zero  money in
out     a ledger entry below zero that is not a      money out
        card payment (withdrawal, bill pay, fee)
fx      one half of a conversion between your own    neither: the money
        accounts (FX_TRANSFER_DEBIT / _CREDIT)       stayed in the account

A conversion is two ledger rows, one per currency. Both are kept, each in its
own currency, with `fx_in` telling the halves apart.

ONE CURRENCY AT A TIME
----------------------
Float gives no exchange rates and this plugin never adds amounts across
currencies. Every query here that returns a total takes %(currency)s and
filters on it. The account list is the one exception: it returns every
account, each in its own currency, and adds nothing up.

Every value is a bound parameter. psycopg2's named style is used, so a
literal percent sign in SQL is written %%.
"""

from __future__ import annotations

from typing import Any

KINDS = ("card", "in", "out", "fx")
FLAGS = ("nofile", "file", "review", "foreign")
PERIODS = (0, 30, 90, 365)
BREAKDOWNS = ("merchant", "category", "person", "card")
MAX_LIMIT = 200

# Float's ledger types in words. Anything not listed is shown title-cased.
_LEDGER_LABELS = {
    "TOPUP": "Top-up",
    "TOPUP_REVERSAL": "Top-up reversed",
    "FUND_WITHDRAWAL": "Withdrawal",
    "FUND_WITHDRAWAL_REVERSAL": "Withdrawal reversed",
    "BILLING_CHARGE": "Float fee",
    "BILLING_REFUND": "Float fee refunded",
    "CASHBACK": "Cashback",
    "CASHBACK_REFUND": "Cashback reversed",
    "FLOAT_COMPENSATION": "Credit from Float",
    "INTEREST": "Interest",
    "INTEREST_REFUND": "Interest reversed",
    "BILL_PAY_WITHDRAWAL": "Bill payment",
    "BILL_PAY_RETURN": "Bill payment returned",
    "DIRECT_PAYMENT_WITHDRAWAL": "Direct payment",
    "DIRECT_PAYMENT_RETURN": "Direct payment returned",
    "PERSONAL_REIMBURSEMENT_WITHDRAWAL": "Reimbursement paid",
    "PERSONAL_REIMBURSEMENT_RETURN": "Reimbursement returned",
    "TRANSFER_IN": "Transfer in",
    "TRANSFER_OUT": "Transfer out",
    "FX_TRANSFER_DEBIT": "Currency conversion",
    "FX_TRANSFER_CREDIT": "Currency conversion",
    "INCOMING_PAD": "Pre-authorised debit in",
    "INCOMING_PAD_REVERSAL": "Pre-authorised debit reversed",
}
_LABEL_SQL = "CASE a.type " + " ".join(
    f"WHEN '{k}' THEN '{v}'" for k, v in _LEDGER_LABELS.items()
) + " ELSE initcap(replace(lower(coalesce(a.type, 'entry')), '_', ' ')) END"

# The one definition every query below starts from.
MOVEMENTS = f"""
mv AS (
    SELECT 'card:' || c.id                                       AS id,
           COALESCE(c.transacted_at, c.created_at)                AS at,
           c.currency,
           CASE WHEN c.type = 'REFUND' THEN 'in' ELSE 'card' END  AS kind,
           false                                                  AS fx_in,
           abs(c.amount)                                          AS amount,
           COALESCE(NULLIF(c.merchant_name, ''), NULLIF(c.merchant_raw_name, ''), 'Card payment') AS who,
           CASE WHEN c.type = 'REFUND' THEN 'Card refund' ELSE 'Card payment' END AS what,
           NULLIF(c.merchant_category_name, '')                   AS category,
           NULLIF(c.card_name, '')                                AS card_name,
           NULLIF(c.user_email, '')                               AS person,
           NULLIF(c.team_name, '')                                AS team,
           c.receipt_count,
           c.accounting_stage,
           c.review_status,
           CASE WHEN c.merchant_currency IS DISTINCT FROM c.currency THEN c.merchant_currency END AS foreign_currency,
           CASE WHEN c.merchant_currency IS DISTINCT FROM c.currency THEN abs(c.merchant_amount) END AS foreign_amount,
           CASE WHEN c.raw->>'float_url' LIKE 'https://%%' THEN c.raw->>'float_url' END AS link,
           NULL::text                                             AS account_type,
           NULLIF(c.merchant_raw_name, '')                        AS raw_name
      FROM float_card_transactions c
     WHERE c.amount IS NOT NULL
    UNION ALL
    SELECT 'acct:' || a.id,
           a.created_at,
           a.currency,
           CASE WHEN a.type IN ('FX_TRANSFER_DEBIT', 'FX_TRANSFER_CREDIT') THEN 'fx'
                WHEN a.amount >= 0 THEN 'in' ELSE 'out' END,
           a.type = 'FX_TRANSFER_CREDIT',
           abs(a.amount),
           COALESCE(NULLIF(a.vendor_name, ''), NULLIF(a.description, ''), {_LABEL_SQL}),
           {_LABEL_SQL},
           NULL, NULL,
           NULLIF(a.spender_email, ''),
           NULLIF(a.team_name, ''),
           0, NULL, NULL, NULL, NULL, NULL,
           a.account_type,
           NULL
      FROM float_account_transactions a
     -- Card payments and refunds are taken from the card table above.
     WHERE a.amount IS NOT NULL AND (a.type IS NULL OR a.type NOT IN ('CAPTURE', 'REFUND'))
)
"""

_WITH = "WITH " + MOVEMENTS.strip() + "\n"

# Signed for a net: money in adds, card payments and other money out take away,
# a conversion is neither.
_SIGNED = "CASE kind WHEN 'in' THEN amount WHEN 'fx' THEN 0 ELSE -amount END"


def escape_like(text: str) -> str:
    """Make typed text match literally inside an ILIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def currencies_sql() -> tuple[str, dict[str, Any]]:
    """Every currency with an account or a movement, most card spend first."""
    return _WITH + """
    SELECT x.currency,
           COALESCE(SUM(m.amount) FILTER (WHERE m.kind = 'card' AND m.at >= now() - interval '90 days'), 0) AS spend_90
      FROM (SELECT currency FROM float_accounts WHERE currency IS NOT NULL
            UNION SELECT currency FROM mv WHERE currency IS NOT NULL) x
 LEFT JOIN mv m ON m.currency = x.currency
  GROUP BY x.currency
  ORDER BY 2 DESC, 1
    """, {}


def accounts_sql() -> tuple[str, dict[str, Any]]:
    """Every account, its balance, where it stood 30 days ago and its last ledger entry."""
    return """
    SELECT a.id, a.type, a.currency, a.balance,
           (SELECT b.balance FROM float_account_balance_daily b
             WHERE b.account_id = a.id AND b.snapshot_date <= (now() AT TIME ZONE 'UTC')::date - 30
          ORDER BY b.snapshot_date DESC LIMIT 1)                               AS balance_30d_ago,
           (SELECT MAX(t.created_at) FROM float_account_transactions t WHERE t.account_id = a.id) AS last_at
      FROM float_accounts a
  ORDER BY a.currency, a.type DESC, a.id
    """, {}


def trend_sql() -> tuple[str, dict[str, Any]]:
    """Daily balance per account for the last 90 days, from the snapshots."""
    return """
    SELECT account_id, snapshot_date AS day, balance
      FROM float_account_balance_daily
     WHERE snapshot_date >= (now() AT TIME ZONE 'UTC')::date - 90 AND balance IS NOT NULL
  ORDER BY account_id, snapshot_date
    """, {}


def summary_sql(currency: str) -> tuple[str, dict[str, Any]]:
    """One row for one currency: the last 30 days, the 30 before, and what needs attention."""
    return _WITH + """
    SELECT COALESCE(SUM(amount) FILTER (WHERE kind = 'card' AND d30), 0)
             - COALESCE(SUM(amount) FILTER (WHERE what = 'Card refund' AND d30), 0)        AS spend_30,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'card' AND d60 AND NOT d30), 0)
             - COALESCE(SUM(amount) FILTER (WHERE what = 'Card refund' AND d60 AND NOT d30), 0) AS spend_prev_30,
           COUNT(*) FILTER (WHERE kind = 'card' AND d30)                                   AS spend_count,
           COUNT(DISTINCT who) FILTER (WHERE kind = 'card' AND d30)                        AS spend_merchants,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'in' AND what <> 'Card refund' AND d30), 0) AS in_30,
           COUNT(*) FILTER (WHERE kind = 'in' AND what <> 'Card refund' AND d30)           AS in_count,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'out' AND d30), 0)                    AS out_30,
           COUNT(*) FILTER (WHERE kind = 'out' AND d30)                                    AS out_count,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'fx' AND d30), 0)                     AS fx_30,
           COUNT(*) FILTER (WHERE kind = 'fx' AND d30)                                     AS fx_count,
           COUNT(*) FILTER (WHERE kind = 'card' AND d365)                                  AS payments_12m,
           COUNT(*) FILTER (WHERE kind = 'card' AND d365 AND receipt_count = 0)            AS no_receipt,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'card' AND d365 AND receipt_count = 0), 0) AS no_receipt_amount,
           COUNT(*) FILTER (WHERE kind = 'card' AND d365 AND accounting_stage = 'IN_REVIEW') AS in_review,
           COUNT(*) FILTER (WHERE kind = 'card' AND d365 AND foreign_currency IS NOT NULL) AS foreign_count,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'card' AND d365 AND foreign_currency IS NOT NULL), 0) AS foreign_amount,
           COUNT(*)                                                                        AS movements,
           MIN(at)                                                                         AS earliest,
           MAX(at)                                                                         AS latest
      FROM (SELECT mv.*,
                   at >= now() - interval '30 days'  AS d30,
                   at >= now() - interval '60 days'  AS d60,
                   at >= now() - interval '365 days' AS d365
              FROM mv WHERE currency = %(currency)s) m
    """, {"currency": currency}


def flow_sql(currency: str) -> tuple[str, dict[str, Any]]:
    """Money in and out per month for one currency, last 12 months. Conversions are neither."""
    return _WITH + """
    SELECT to_char(date_trunc('month', at), 'YYYY-MM')              AS month,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'in'), 0)       AS money_in,
           COALESCE(SUM(amount) FILTER (WHERE kind IN ('card', 'out')), 0) AS money_out
      FROM mv
     WHERE currency = %(currency)s AND kind <> 'fx'
       AND at >= date_trunc('month', now()) - interval '11 months'
  GROUP BY 1
  ORDER BY 1
    """, {"currency": currency}


def breakdown_sql(currency: str, by: str, top: int = 8) -> tuple[str, dict[str, Any]]:
    """Card spend in one currency over 12 months, grouped one of four ways."""
    column = {"merchant": "who", "category": "category", "person": "person", "card": "card_name"}[by]
    return _WITH + f"""
    SELECT COALESCE({column}, 'Not set') AS label, SUM(amount) AS total, COUNT(*) AS payments
      FROM mv
     WHERE currency = %(currency)s AND kind = 'card' AND at >= now() - interval '365 days'
  GROUP BY 1
  ORDER BY 2 DESC, 1
     LIMIT %(top)s
    """, {"currency": currency, "top": top}


def filtered(
    *,
    currency: str = "",
    q: str = "",
    kind: str = "",
    flags: list[str] | None = None,
    days: int = 90,
    who: str = "",
) -> tuple[str, dict[str, Any]]:
    """(sql, params): a WITH list ending in `f`, the movements a filter matches.

    The one definition of "what the list shows". The page and the CSV export
    (float_financial_analytics_export) both read from `f`, so a file can never
    hold different rows from the screen. An empty currency means every
    currency; the page always passes one.

    Unknown kinds and flags are ignored rather than refused: they come from a
    URL, and a stale bookmark should show the list, not an error.
    """
    where = ["true"]
    params: dict[str, Any] = {}
    if currency:
        where.append("currency = %(currency)s")
        params["currency"] = currency
    if kind in KINDS:
        where.append("kind = %(kind)s")
        params["kind"] = kind
    if days and int(days) > 0:
        where.append("at >= now() - make_interval(days => %(days)s)")
        params["days"] = int(days)
    for flag in flags or []:
        if flag == "nofile":
            where.append("kind = 'card' AND receipt_count = 0")
        elif flag == "file":
            where.append("receipt_count > 0")
        elif flag == "review":
            where.append("kind = 'card' AND accounting_stage = 'IN_REVIEW'")
        elif flag == "foreign":
            where.append("foreign_currency IS NOT NULL")
    if who:
        where.append("who = %(who)s")
        params["who"] = who
    text = " ".join((q or "").split())
    if text:
        # Every word must appear somewhere in what the row shows.
        for n, word in enumerate(text.split()[:6]):
            where.append(f"hay ILIKE %(w{n})s")
            params[f"w{n}"] = f"%{escape_like(word)}%"
    clause = " AND ".join(f"({w})" for w in where)
    base = _WITH + f""",
    f AS (
        SELECT * FROM (
            SELECT mv.*,
                   concat_ws(' ', who, raw_name, what, category, card_name, person, team, currency, foreign_currency,
                             trim(to_char(amount, 'FM999999999990.00')), to_char(at, 'YYYY-MM-DD'), to_char(at, 'FMMonth')) AS hay
              FROM mv) h
         WHERE {clause}
    )
    """
    return base, params


def build_transactions_query(
    *,
    currency: str,
    q: str = "",
    kind: str = "",
    flags: list[str] | None = None,
    days: int = 90,
    who: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[str, str, dict[str, Any]]:
    """(totals_sql, rows_sql, params) for one page of the transaction list."""
    base, params = filtered(currency=currency, q=q, kind=kind, flags=flags, days=days, who=who)
    params = {**params, "limit": max(1, min(int(limit), MAX_LIMIT)), "offset": max(0, int(offset))}
    totals = base + f"""
    SELECT COUNT(*) AS total,
           COALESCE(SUM({_SIGNED}), 0) AS net,
           COALESCE(SUM(amount) FILTER (WHERE kind = 'card'), 0) AS card_spend
      FROM f
    """
    rows = base + """
    SELECT id, at, currency, kind, fx_in, amount, who, what, category, card_name, person, team,
           receipt_count, accounting_stage, review_status, foreign_currency, foreign_amount, link, account_type
      FROM f
  ORDER BY at DESC NULLS LAST, id
     LIMIT %(limit)s OFFSET %(offset)s
    """
    return totals, rows, params
