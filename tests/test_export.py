"""CSV exports against a real Postgres. See tests/README.md.

Needs the same throwaway database as test_home_sql.py (the migration plus
tests/seed_home.sql, invented data). Rows this test adds are rolled back.

    python tests/test_export.py
"""
import csv, io, os, sys
from datetime import date
from decimal import Decimal
import psycopg2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import float_financial_analytics_home as H
import float_financial_analytics_export as X

conn = psycopg2.connect(
    host=os.environ.get("PGHOST", "127.0.0.1"), port=int(os.environ.get("PGPORT", "55433")),
    user=os.environ.get("PGUSER", "postgres"), password=os.environ.get("PGPASSWORD", "test"),
    dbname=os.environ.get("PGDATABASE", "floathome"),
)
fails = []

def check(label, cond, extra=""):
    if not cond: fails.append(f"{label}   {extra}")

def run(sql, params):
    cur = conn.cursor()
    cur.execute(sql, params)
    return [d[0] for d in cur.description], cur.fetchall()

def export(what, **kw):
    """The file exactly as the route builds it, read back the way a spreadsheet would."""
    max_rows = kw.pop("max_rows", X.MAX_ROWS)
    header, rows = run(*X.build(what, max_rows=max_rows, **kw))
    text = X.csv_text(header, rows[:max_rows])
    parsed = list(csv.reader(io.StringIO(text.lstrip(X.BOM))))
    return text, parsed[0], [dict(zip(parsed[0], r)) for r in parsed[1:]], len(rows) > max_rows

def listed(currency="CAD", **kw):
    kw.setdefault("days", 90)
    totals_sql, _, params = H.build_transactions_query(currency=currency, **kw)
    _, rows = run(totals_sql, params)
    return int(rows[0][0]), Decimal(rows[0][1])

# --- The file holds exactly the rows the list counts, for every filter
cases = [dict(), dict(days=0), dict(days=30), dict(kind="card"), dict(kind="in"), dict(kind="out"), dict(kind="fx"),
         dict(flags=["nofile"]), dict(flags=["file"]), dict(flags=["review"]), dict(flags=["foreign"]),
         dict(q="juniper"), dict(q="travel"), dict(kind="card", flags=["nofile"], q="a"), dict(q="zzzz-nothing")]
for currency in ("CAD", "USD"):
    for kw in cases:
        total, net = listed(currency, **kw)
        _, header, rows, cut = export("transactions", currency=currency, **{"days": 90, **kw})
        check(f"{currency} {kw}: as many rows as the list counts", len(rows) == total and not cut, (len(rows), total))
        # The list's net leaves conversions out (the money stayed in the account); so does this sum.
        moved = sum((Decimal(r["Amount"]) for r in rows if r["Type"] != "Currency conversion"), Decimal(0))
        check(f"{currency} {kw}: signed amounts add up to the list's net", moved == net, (moved, net))
        check(f"{currency} {kw}: every row is in that currency", all(r["Currency"] == currency for r in rows))

text, header, rows, _ = export("transactions", currency="CAD", days=0)
check("header", header == ["Date", "Time (UTC)", "Type", "Description", "Category", "Card", "Person", "Team", "Currency", "Amount",
                           "Charged in", "Charged amount", "Receipts", "Accounting stage", "Review", "Vendor", "GL code",
                           "Account", "Link", "Float ID"], header)
check("starts with a byte-order mark, lines end in CRLF", text.startswith(X.BOM + "Date,") and text.count("\r\n") == len(rows) + 1 and "\n" not in text.replace("\r\n", ""))
ids = [r["Float ID"] for r in rows]
check("one row per movement", len(ids) == len(set(ids)), len(ids) - len(set(ids)))
check("a card payment is one row, from the card table", not [i for i in ids if i.startswith("acct:") and "CAPTURE" in i] and
      sum(1 for r in rows if r["Type"] == "Card payment") == run("SELECT COUNT(*) FROM float_card_transactions WHERE currency = 'CAD' AND type <> 'REFUND'", {})[1][0][0])
check("card payments are negative, refunds positive",
      all(Decimal(r["Amount"]) < 0 for r in rows if r["Type"] == "Card payment") and all(Decimal(r["Amount"]) > 0 for r in rows if r["Type"] == "Card refund"))
check("dates are ISO days, newest first", all(len(r["Date"]) == 10 and r["Date"][4] == "-" for r in rows) and [r["Date"] for r in rows] == sorted((r["Date"] for r in rows), reverse=True))
check("amounts are plain decimals with two places", all(r["Amount"].lstrip("-").replace(".", "").isdigit() and len(r["Amount"].split(".")[1]) == 2 for r in rows),
      [r["Amount"] for r in rows][:3])
check("receipts only on card rows", all((r["Receipts"] != "") == r["Float ID"].startswith("card:") for r in rows))
check("stage in words", {r["Accounting stage"] for r in rows} <= {"", "In review", "Ready to export", "Exported"}, {r["Accounting stage"] for r in rows})
fx = [r for r in rows if r["Type"] == "Currency conversion"]
check("a conversion carries a sign", fx and all(Decimal(r["Amount"]) != 0 for r in fx), fx[:1])

# --- Every currency in one file
_, _, all_rows, _ = export("transactions", days=0)
n_cad, n_usd = listed("CAD", days=0)[0], listed("USD", days=0)[0]
check("all currencies: the two lists together", len(all_rows) == n_cad + n_usd and {r["Currency"] for r in all_rows} == {"CAD", "USD"}, (len(all_rows), n_cad, n_usd))
fx_all = [r for r in all_rows if r["Type"] == "Currency conversion"]
check("all currencies: a conversion is two rows of opposite sign", len(fx_all) >= 2 and
      {(Decimal(r["Amount"]) > 0) for r in fx_all} == {True, False}, [(r["Currency"], r["Amount"]) for r in fx_all])

# --- Paperwork columns, and text somebody else typed
cur = conn.cursor()
cur.execute("""INSERT INTO float_vendors (id, name) VALUES ('ex-v1', 'Example Vendor Ltd')""")
cur.execute("""
    INSERT INTO float_card_transactions (id, type, transacted_at, created_at, amount, currency, merchant_amount, merchant_currency,
                                         merchant_name, merchant_category_name, card_name, user_email, team_name, vendor_id,
                                         receipt_count, accounting_stage, review_status, raw)
    VALUES ('ex-1', 'CAPTURE', now() - interval '1 hour', now(), 12.50, 'CHF', 12.50, 'CHF', '=HYPERLINK("http://example.com","x")', 'Software',
            'Example card', 'someone@example.com', 'Example team', 'ex-v1', 2, 'READY_TO_EXPORT', 'CHANGES_REQUESTED',
            '{"lines":[{"gl_code":{"external_id":"6100"}},{"gl_code":{"external_id":"6200"}},{"gl_code":{"external_id":"6100"}},{"gl_code":null}]}'),
           ('ex-2', 'CAPTURE', now() - interval '2 hours', now(), 1.005, 'CHF', 1.005, 'CHF', E'Line one\\nline, "two"', NULL,
            '+41 card', '@handle', '-team', NULL, 0, 'IN_REVIEW', NULL, '{"lines":"not a list"}')""")
cur.execute("""INSERT INTO float_account_transactions (id, type, created_at, amount, currency, account_type, description, gl_code_external_id)
               VALUES ('ex-a1', 'BILLING_CHARGE', now() - interval '3 hours', -9.00, 'CHF', 'DEBIT', 'Example fee', '7000'),
                      ('ex-a2', 'CAPTURE', now() - interval '1 hour', -12.50, 'CHF', 'CREDIT', 'the same card payment again', NULL)""")
text, _, rows, _ = export("transactions", currency="CHF", days=0)
by = {r["Float ID"]: r for r in rows}
check("the ledger copy of a card payment is not exported", set(by) == {"card:ex-1", "card:ex-2", "acct:ex-a1"}, sorted(by))
r = by["card:ex-1"]
check("vendor, GL codes once each, receipts, stage and review in words",
      r["Vendor"] == "Example Vendor Ltd" and r["GL code"] == "6100; 6200" and r["Receipts"] == "2"
      and r["Accounting stage"] == "Ready to export" and r["Review"] == "Changes Requested", r)
check("a formula in a merchant name is neutralised", r["Description"].startswith("'=HYPERLINK") and ",'=HYPERLINK" not in text.replace('"\'=HYPERLINK', ""), r["Description"])
r = by["card:ex-2"]
check("text starting with + - @ is neutralised; the amount stays a number",
      r["Card"] == "'+41 card" and r["Person"] == "'@handle" and r["Team"] == "'-team" and r["Amount"] == "-1.005", r)
check("a line break inside a name does not break the row", r["Description"] == 'Line one line, "two"' and len(rows) == 3, r["Description"])
check("lines that are not a list give no GL code, not an error", r["GL code"] == "")
r = by["acct:ex-a1"]
check("a ledger entry: its own GL code, its account, no receipts", r["GL code"] == "7000" and r["Account"] == "Cash account" and r["Receipts"] == "" and r["Amount"] == "-9.00", r)

# --- Bills, payments, reimbursements
cur.execute("""
    INSERT INTO float_bills (id, status, export_status, invoice_number, invoice_date, due_date, memo, payee_name, creator_email, amount, currency, created_at) VALUES
      ('ex-b1', 'PENDING_PAYMENT', 'READY_FOR_EXPORT', 'EX-001', CURRENT_DATE - 10, CURRENT_DATE + 20, '@memo', 'Example Supplier', 'someone@example.com', 1000, 'CHF', now() - interval '9 days'),
      ('ex-b2', 'PAID', 'EXPORTED', 'EX-002', CURRENT_DATE - 40, CURRENT_DATE - 10, NULL, 'Example Supplier', NULL, 250, 'CHF', now() - interval '40 days'),
      ('ex-b3', 'PAID', NULL, 'EX-003', NULL, NULL, NULL, 'Other Example', NULL, 75, 'SEK', now() - interval '200 days')""")
cur.execute("""
    INSERT INTO float_payments (id, payment_date, status, resource_id, resource_type, amount, currency, failure_reason) VALUES
      ('ex-p1', CURRENT_DATE - 5,  'SENT',            'ex-b1', 'BILL', 400, 'CHF', NULL),
      ('ex-p2', CURRENT_DATE - 4,  'FAILED',          'ex-b1', 'BILL', 600, 'CHF', 'Example reason'),
      ('ex-p3', CURRENT_DATE - 3,  'FUNDS_WITHDRAWN', 'ex-b1', 'BILL', 100, 'CHF', NULL),
      ('ex-p4', CURRENT_DATE - 30, 'MARKED_AS_PAID',  'ex-b2', 'BILL', 250, 'CHF', NULL),
      ('ex-p5', CURRENT_DATE - 2,  'SENT',            'ex-e1', 'EXPENSE_REPORT', 80, 'CHF', NULL)""")
cur.execute("""
    INSERT INTO float_reimbursements (id, title, requester_email, team_name, approval_state, payment_status, marked_as_paid, amount, currency, expense_count, created_at, approved_at)
    VALUES ('ex-e1', 'Example trip', 'someone@example.com', 'Example team', 'APPROVED', 'SENT', false, 80, 'CHF', 3, now() - interval '12 days', now() - interval '6 days')""")
_, header, rows, _ = export("bills", currency="CHF", days=90)
by = {r["Float ID"]: r for r in rows}
check("bills: the two in the period and the currency", set(by) == {"ex-b1", "ex-b2"}, sorted(by))
check("bills: paid so far counts money that left, not a failed payment",
      by["ex-b1"]["Paid so far"] == "500.00" and by["ex-b1"]["Amount"] == "1000.00" and by["ex-b2"]["Paid so far"] == "250.00", by["ex-b1"])
check("bills: status in words, memo neutralised", by["ex-b1"]["Status"] == "Pending Payment" and by["ex-b1"]["Memo"] == "'@memo", by["ex-b1"])
check("bills: all currencies, all time, a bill with no invoice date dated by when it was entered", {r["Float ID"] for r in export("bills", days=0)[2]} >= {"ex-b1", "ex-b2", "ex-b3"})
_, _, rows, _ = export("payments", currency="CHF", days=90)
by = {r["Float ID"]: r for r in rows}
check("payments: five, each saying what it was for and to whom",
      len(by) == 5 and by["ex-p1"]["For"] == "Bill" and by["ex-p1"]["Paid to"] == "Example Supplier" and by["ex-p1"]["Invoice or report"] == "EX-001"
      and by["ex-p5"]["For"] == "Reimbursement" and by["ex-p5"]["Paid to"] == "someone@example.com" and by["ex-p2"]["Failure reason"] == "Example reason", by.get("ex-p5"))
check("payments: the period applies", {r["Float ID"] for r in export("payments", currency="CHF", days=4)[2]} == {"ex-p2", "ex-p3", "ex-p5"})
_, _, rows, _ = export("reimbursements", currency="CHF", days=90)
check("reimbursements: one row with its states and count",
      len(rows) == 1 and rows[0]["Approval"] == "Approved" and rows[0]["Payment"] == "Sent" and rows[0]["Marked as paid"] == "no"
      and rows[0]["Expenses"] == "3" and rows[0]["Amount"] == "80.00", rows[:1])

# --- The cap, names, helpers
_, _, rows, cut = export("transactions", currency="CAD", days=0, max_rows=5)
check("cap: five rows, and the file says it was cut short", len(rows) == 5 and cut)
_, _, rows, cut = export("transactions", currency="CAD", days=0, max_rows=n_cad)
check("cap: exactly as many rows as there are is not cut short", len(rows) == n_cad and not cut)
check("file names", X.filename("transactions", "cad", 90, date(2026, 3, 14)) == "float-transactions-CAD-90d-2026-03-14.csv"
      and X.filename("bills", "", 0, date(2026, 3, 14)) == "float-bills-all-currencies-all-2026-03-14.csv"
      and X.filename("payments", '../x"y', 30, date(2026, 3, 14)) == "float-payments-XY-30d-2026-03-14.csv")
check("amounts", [X.amount_text(Decimal(v)) for v in ("5", "5.5", "5.5000", "-0.1250", "1.005", "1.23456")] == ["5.00", "5.50", "5.50", "-0.125", "1.005", "1.2346"],
      [X.amount_text(Decimal(v)) for v in ("5", "5.5", "5.5000", "-0.1250", "1.005", "1.23456")])
try:
    X.build("users"); check("an unknown export is refused", False)
except ValueError:
    pass
conn.rollback()

# --- An empty install: a header row and nothing else
cur = conn.cursor()
for t in ("float_card_transactions", "float_account_transactions", "float_bills", "float_payments", "float_reimbursements", "float_vendors"):
    cur.execute(f"DELETE FROM {t}")
for what in X.EXPORTS:
    text, header, rows, cut = export(what, days=0)
    check(f"{what}: empty install gives a header and no rows", header and rows == [] and not cut and text.count("\r\n") == 1)
conn.rollback()

if fails:
    print(f"FAILED {len(fails)} check(s):")
    for f in fails: print("  -", f)
    sys.exit(1)
print("OK — all export checks passed")
