"""Home-tab queries against a real Postgres. See tests/README.md.

Needs a throwaway database holding storage/migrations/001_float_core.sql and
tests/seed_home.sql (invented data, relative to now()). Connection from the
usual PG* variables; defaults to postgres@127.0.0.1:55433/floathome.

    python tests/test_home_sql.py
"""
import os, sys, psycopg2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import float_financial_analytics_home as H

conn = psycopg2.connect(
    host=os.environ.get("PGHOST", "127.0.0.1"), port=int(os.environ.get("PGPORT", "55433")),
    user=os.environ.get("PGUSER", "postgres"), password=os.environ.get("PGPASSWORD", "test"),
    dbname=os.environ.get("PGDATABASE", "floathome"),
)
fails = []

def q(query):
    sql, params = query
    cur = conn.cursor()
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.rollback()
    return rows

def tx(currency="CAD", **kw):
    kw.setdefault("days", 90)
    totals_sql, rows_sql, params = H.build_transactions_query(currency=currency, **kw)
    return q((totals_sql, params))[0], q((rows_sql, params))

def check(label, cond, extra=""):
    if not cond: fails.append(f"{label}   {extra}")

def near(a, b): return a is not None and abs(float(a) - b) < 0.005

# --- A card payment is one row although Float also lists it in the ledger
totals, rows = tx(days=0, limit=200)
ids = [r["id"] for r in rows]
check("18 movements in CAD", totals["total"] == 18 and len(rows) == 18, totals["total"])
check("no ledger copy of a card payment or refund is a row", not [i for i in ids if i.startswith("acct:at-ct-")], ids)
check("each card payment is there once", sorted(i for i in ids if i.startswith("card:ct-0") or i.startswith("card:ct-1")) == [f"card:ct-{n:02d}" for n in range(1, 13)])
check("newest first", [r["at"] for r in rows] == sorted((r["at"] for r in rows), reverse=True))
by = {r["id"]: r for r in rows}

p = by["card:ct-06"]
check("card payment: merchant, category, card, person", (p["who"], p["category"], p["card_name"], p["person"], p["kind"]) == ("Juniper Air", "Travel", "Travel", "blake@example.test", "card"), p)
check("charged in another currency: the original amount is kept", p["foreign_currency"] == "USD" and near(p["foreign_amount"], 580) and near(p["amount"], 800), p)
check("charged in the same currency: no original amount", by["card:ct-01"]["foreign_currency"] is None and by["card:ct-01"]["foreign_amount"] is None)
check("the Float link is kept when it is an https address", by["card:ct-01"]["link"] == "https://app.floatfinancial.com/spend/ct-01")
check("a link that is not https is dropped", by["card:ct-04"]["link"] is None and by["card:ct-03"]["link"] is None)
r = by["card:ct-r1"]
check("a refund is money in, labelled as a refund", (r["kind"], r["what"]) == ("in", "Card refund") and near(r["amount"], 50), r)
check("a top-up takes its description; interest takes its type in words",
      (by["acct:at-top-1"]["who"], by["acct:at-top-1"]["what"], by["acct:at-int-1"]["who"]) == ("Top-up from bank", "Top-up", "Interest"), by["acct:at-top-1"])
check("a ledger entry below zero is other money out, named by its vendor when there is one",
      (by["acct:at-wd-1"]["kind"], by["acct:at-wd-1"]["who"], by["acct:at-bill-1"]["who"], by["acct:at-bill-1"]["what"]) == ("out", "Withdrawal", "Maple Legal LLP", "Bill payment"), by["acct:at-wd-1"])
f = by["acct:at-fx-in"]
check("a conversion: this currency's half, marked as coming in", (f["kind"], f["fx_in"], f["what"]) == ("fx", True, "Currency conversion") and near(f["amount"], 1370), f)
check("the other currency's half is not on this currency's page", "acct:at-fx-out" not in ids)

# --- The other currency has its own page
u_totals, u_rows = tx("USD", days=0)
check("USD: its card payment, its top-up, its half of the conversion", sorted(r["id"] for r in u_rows) == ["acct:at-fx-out", "acct:at-top-2", "card:ct-13"], [r["id"] for r in u_rows])
check("USD half of the conversion is marked as going out", {r["id"]: r["fx_in"] for r in u_rows}["acct:at-fx-out"] is False)

# --- Totals against a direct sum
totals, rows = tx()
check("90 days: 16 rows", totals["total"] == 16, totals["total"])
check("net: money in, less card spend and other money out; a conversion is neither", near(totals["net"], 5062.50 - 2400 - 650), totals["net"])
check("card spend", near(totals["card_spend"], 2400), totals["card_spend"])

# --- Filters
for label, kw, want in [
    ("type: card payments", {"kind": "card"}, 10), ("type: money in", {"kind": "in"}, 3),
    ("type: other money out", {"kind": "out"}, 2), ("type: conversions", {"kind": "fx"}, 1),
    ("no receipt", {"flags": ["nofile"]}, 6), ("has a receipt", {"flags": ["file"]}, 4),
    ("still in review", {"flags": ["review"]}, 6), ("charged in another currency", {"flags": ["foreign"]}, 2),
    ("two filters together", {"flags": ["nofile", "foreign"]}, 2), ("an unknown filter is ignored", {"flags": ["bogus"]}, 16),
    ("an unknown type is ignored", {"kind": "bogus"}, 16),
    ("30 days", {"days": 30}, 13), ("12 months", {"days": 365}, 17), ("everything", {"days": 0}, 18),
    ("one merchant, 12 months", {"who": "Juniper Air", "days": 365}, 4),
]:
    t, rws = tx(**kw)
    check(f"filter: {label}", t["total"] == want and len(rws) == min(want, 50), t["total"])

# --- Search
for label, text, want in [
    ("part of a merchant name", "northwind", 5), ("any case", "NORTHWIND", 5),
    ("two words, both must match", "juniper travel", 4), ("the name on the card statement", "*0042", 10),
    ("a category", "office", 2), ("a person", "avery", 5), ("a card", "engineering tools", 5),
    ("an amount", "800.00", 1), ("a type", "interest", 1), ("no match", "zzzz", 0),
]:
    t, _ = tx(q=text)
    check(f"search: {label}", t["total"] == want, t["total"])
check("search: a percent sign is literal", tx(q="50%", days=0)[0]["total"] == 1)
check("search: an underscore is literal", tx(q="%_off", days=0)[0]["total"] == 1 and tx(q="_", days=0)[0]["total"] == 1)
check("search: an injection attempt is just text", tx(q="'; DROP TABLE float_accounts; --")[0]["total"] == 0 and q(H.accounts_sql()))

# --- Paging
first, last = tx(limit=5)[1], tx(limit=5, offset=15)[1]
check("paging: five newest, then the last one", len(first) == 5 and len(last) == 1 and first[0]["id"] == "card:ct-01" and last[0]["id"] == "card:ct-10", [r["id"] for r in first])
check("paging: the limit is capped", H.build_transactions_query(currency="CAD", limit=99999)[2]["limit"] == H.MAX_LIMIT)

# --- Summary
s = q(H.summary_sql("CAD"))[0]
check("spend, 30 days: payments less the refund", near(s["spend_30"], 1550) and s["spend_count"] == 8 and s["spend_merchants"] == 2, s["spend_30"])
check("spend, the 30 days before", near(s["spend_prev_30"], 800), s["spend_prev_30"])
check("money in, 30 days: the top-up and the interest, not the refund or the conversion", near(s["in_30"], 5012.50) and s["in_count"] == 2, s["in_30"])
check("other money out, 30 days", near(s["out_30"], 400) and s["out_count"] == 1, s["out_30"])
check("converted, 30 days", near(s["fx_30"], 1370) and s["fx_count"] == 1, s["fx_30"])
check("needs attention: no receipt, of the payments in 12 months", (s["no_receipt"], s["payments_12m"]) == (6, 11) and near(s["no_receipt_amount"], 1640), (s["no_receipt"], s["payments_12m"]))
check("needs attention: still in review", s["in_review"] == 6, s["in_review"])
check("needs attention: charged in another currency", s["foreign_count"] == 2 and near(s["foreign_amount"], 900), s["foreign_count"])
check("movements counted for the currency only", s["movements"] == 18 and q(H.summary_sql("USD"))[0]["movements"] == 3)
u = q(H.summary_sql("USD"))[0]
check("USD summary: its own spend and its half of the conversion", near(u["spend_30"], 75) and near(u["fx_30"], 1000) and near(u["in_30"], 0), u["spend_30"])

# --- Money in and out by month
flow = q(H.flow_sql("CAD"))
check("flow: 12 months of money out is card spend plus other money out", near(sum(m["money_out"] for m in flow), 3300 + 650), sum(m["money_out"] for m in flow))
check("flow: money in includes the refund, not the conversion", near(sum(m["money_in"] for m in flow), 5062.50), sum(m["money_in"] for m in flow))
check("flow: months in order, at most 12", [m["month"] for m in flow] == sorted(m["month"] for m in flow) and len(flow) <= 12)

# --- Where the money goes
for by_, want in [("merchant", [("Northwind Cloud", 1300, 6), ("Juniper Air", 1200, 3), ("Harbour Print", 800, 2)]),
                  ("category", [("Software", 1300, 6), ("Travel", 1200, 3), ("Office", 800, 2)]),
                  ("person", [("blake@example.test", 2000, 5), ("avery@example.test", 1300, 6)]),
                  ("card", [("Travel", 2000, 5), ("Engineering tools", 1300, 6)])]:
    got = [(b["label"], float(b["total"]), b["payments"]) for b in q(H.breakdown_sql("CAD", by_))]
    check(f"breakdown by {by_}: card spend over 12 months, largest first", got == [(a, float(b), c) for a, b, c in want], got)
check("breakdown: the top count is honoured", len(q(H.breakdown_sql("CAD", "merchant", top=2))) == 2)

# --- Accounts
acc = {a["id"]: a for a in q(H.accounts_sql())}
check("every account, whatever its currency", sorted(acc) == ["acc-cad-credit", "acc-cad-debit", "acc-usd-debit"])
check("the balance 30 days ago comes from the snapshot on or before that day", near(acc["acc-cad-debit"]["balance_30d_ago"], 10750), acc["acc-cad-debit"]["balance_30d_ago"])
check("no snapshot that old: no comparison", acc["acc-usd-debit"]["balance_30d_ago"] is None and acc["acc-cad-credit"]["balance_30d_ago"] is None)
check("the last ledger entry is found per account", acc["acc-cad-debit"]["last_at"] is not None and acc["acc-cad-credit"]["last_at"] is None)
trend = q(H.trend_sql())
check("trend: one point a day, per account, oldest first", [t["account_id"] for t in trend].count("acc-cad-debit") == 60 and trend[0]["day"] < trend[59]["day"])
check("currencies: the one with the most card spend first", [c["currency"] for c in q(H.currencies_sql())] == ["CAD", "USD"])

# --- Nothing stored
cur = conn.cursor()
for t in ("float_card_transactions", "float_account_transactions", "float_account_balance_daily", "float_accounts"):
    cur.execute(f"DELETE FROM {t}")
empty = True
try:
    cur.execute(*H.currencies_sql()); none = cur.fetchall()
    cur.execute(*H.summary_sql("CAD")); row = cur.fetchone()
    t_sql, r_sql, prm = H.build_transactions_query(currency="CAD")
    cur.execute(t_sql, prm); cnt = cur.fetchone()[0]
    cur.execute(*H.accounts_sql()); a = cur.fetchall()
    empty = none == [] and row[0] == 0 and cnt == 0 and a == []
except Exception as exc:
    empty = False; fails.append(f"empty install raised   {exc}")
conn.rollback()
check("an empty install answers with zeros, not an error", empty)

if fails:
    print(f"FAILED {len(fails)} check(s):")
    for f in fails: print("  -", f)
    sys.exit(1)
print("OK — all home query checks passed")
