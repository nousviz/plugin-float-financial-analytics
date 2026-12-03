"""The semantic layer stays complete, and the insight cards run. See tests/README.md.

Part 1 needs only PyYAML: every column the migrations create is described in
semantics.yaml, every declared table has a datasets: entry, the insight cards
are safe on an empty install and never select a name, and there are enough
eval questions.

Part 2 runs each insight's SQL, exactly as written, on Postgres: against a
known state added on top of the Home seed (database `floathome`, the same one
test_home_sql.py uses) and against no data at all. Skipped with a message
when that database is not reachable. Nothing is committed.
"""
import os, re, sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []

def check(label, cond, extra=""):
    if not cond: fails.append(f"{label}   {extra}")

def load(name):
    with open(os.path.join(ROOT, name)) as fh:
        return yaml.safe_load(fh) or {}

manifest, sem = load("plugin.yaml"), load("semantics.yaml")
insights, evals = load("insights.yaml"), load("evals/questions.yaml")

# --- Columns the migrations create
created = {}
mig = os.path.join(ROOT, "storage", "migrations")
for name in sorted(os.listdir(mig)):
    if not name.endswith(".sql") or name.endswith("_down.sql"):
        continue
    sql = re.sub(r"--[^\n]*", "", open(os.path.join(mig, name)).read())
    for m in re.finditer(r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+(\w+)\s*\((.*?)\)\s*;", sql, re.S | re.I):
        cols, depth = created.setdefault(m.group(1), []), 0
        for line in m.group(2).split("\n"):
            words = line.strip().split()
            if depth == 0 and words and re.match(r"^\w+$", words[0]) and words[0].upper() not in ("PRIMARY", "UNIQUE", "CONSTRAINT", "FOREIGN", "CHECK"):
                cols.append(words[0])
            depth += line.count("(") - line.count(")")
    for m in re.finditer(r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN(?:\s+IF\s+NOT\s+EXISTS)?\s+(\w+)", sql, re.I):
        created.setdefault(m.group(1), []).append(m.group(2))

declared = manifest["databases"]["postgres"]["tables"]
check("the migrations create exactly the declared tables", sorted(created) == sorted(declared), sorted(created))
check("152 columns found", sum(len(c) for c in created.values()) == 152, sum(len(c) for c in created.values()))

shared, tables = sem.get("columns") or {}, sem.get("tables") or {}
def text(v): return " ".join(str(v or "").split())
missing = [f"{t}.{c}" for t, cs in created.items() for c in cs
           if not text(((tables.get(t) or {}).get("columns") or {}).get(c)) and not text(shared.get(c))]
check("every created column is described", not missing, missing)
stale = [f"{t}.{c}" for t, body in tables.items() for c in (body.get("columns") or {}) if c not in created.get(t, [])]
check("no description for a column that does not exist", not stale, stale)
check("no described table that does not exist", all(t in created for t in tables), [t for t in tables if t not in created])
check("no shared description that no table uses",
      all(any(c in cs for cs in created.values()) for c in shared), list(shared))

# --- Tables
ds = {d["name"]: d for d in manifest.get("datasets") or []}
check("every declared table has a datasets: entry, and no extras", sorted(ds) == sorted(declared), sorted(ds))
check("each has a label, a type and a description",
      all(d.get("label") and d.get("semantic_type") in ("fact", "dimension", "internal") and text(d.get("description")) for d in ds.values()))
facts = [d for d in ds.values() if d["semantic_type"] == "fact"]
check("fact tables carry a second paragraph of notes", facts and all("\n\n" in d["description"].strip() for d in facts),
      [d["name"] for d in facts if "\n\n" not in d["description"].strip()])

# --- Metrics, context, user context
mets = sem.get("metrics") or {}
check("every metric has a label, a definition, a source and a formula",
      mets and all(m.get("label") and text(m.get("definition")) and m.get("source") and m.get("formula") for m in mets.values()),
      [k for k, m in mets.items() if not (m.get("label") and m.get("definition") and m.get("source") and m.get("formula"))])
for section in ("entities", "rules", "glossary", "sensitive", "not_in_this_data"):
    check(f"context section: {section}", bool(sem.get(section)))
check("every rule is one piece of text", all(isinstance(r, str) for r in sem.get("rules") or []),
      [r for r in sem.get("rules") or [] if not isinstance(r, str)])
uc = sem.get("user_context") or []
check("user context: four fields, each says where it is added and how it is read",
      [u.get("id") for u in uc] == ["receipt", "accounting_code", "vendor", "bill_memo"]
      and all(u.get(k) for u in uc for k in ("label", "applies_to", "added_in", "read_from", "counts_when", "example")))
# A read_from that names a column must name one that exists.
for u in uc:
    for t, c in re.findall(r"(float_\w+)\.(\w+)", u.get("read_from", "")):
        check(f"user context {u['id']}: {t}.{c} exists", c in created.get(t, []))

# --- Insight cards
qs = insights.get("queries") or []
ids = [q.get("id") for q in qs]
check("insight ids are unique", len(ids) == len(set(ids)) and all(ids), ids)
check("every card has a label, a description, a severity, SQL and fallback_empty",
      qs and all(q.get("label") and text(q.get("description")) and q.get("severity") in ("info", "warning", "critical")
                 and q.get("sql") and q.get("fallback_empty") is True for q in qs))
check("no percent sign in any insight SQL", not [q["id"] for q in qs if "%" in q["sql"]], [q["id"] for q in qs if "%" in q["sql"]])
# A card may count and add up, never name: no column that holds a name, an
# email or free text may appear anywhere in a card's SQL.
NAMING = ("merchant_name", "merchant_raw_name", "card_name", "user_email", "spender_email", "requester_email",
          "creator_email", "payee_name", "vendor_name", "memo", "invoice_number", "title", "description",
          "failure_reason", "first_name", "last_name", "email", "last_four_digits", "funding_source_name", "raw")
def names_used(sql):
    return [w for w in NAMING if re.search(rf"\b{w}\b", sql.lower())]
named = {q["id"]: names_used(q["sql"]) for q in qs if names_used(q["sql"])}
check("no insight reads a name, an email or free text", not named, named)
check("only statements that read", all(re.match(r"\s*(with|select)\b", q["sql"], re.I) and not re.search(r"\b(insert|update|delete|drop|alter|truncate|grant)\b", q["sql"], re.I) for q in qs))
def tables_read(sql):
    low = sql.lower()
    ctes = set(re.findall(r"\b(\w+)\s+as\s*\(", low))
    found = set(re.findall(r"(?<!distinct )(?<!epoch )\b(?:from|join)\s+([a-z_][a-z0-9_]*)\b(?!\s*[.(])", low))
    return found - ctes
check("only this plugin's tables", all(tables_read(q["sql"]) <= set(declared) for q in qs),
      {q["id"]: sorted(tables_read(q["sql"]) - set(declared)) for q in qs if tables_read(q["sql"]) - set(declared)})

# --- Eval questions
ev = evals.get("questions") or []
check("eight or more eval questions, each with key points", len(ev) >= 8 and all(e.get("question") and len(e.get("key_points") or []) >= 2 for e in ev), len(ev))

# --- Part 2: the insight SQL on Postgres
ran = False
try:
    import psycopg2
    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"), port=int(os.environ.get("PGPORT", "55433")),
        user=os.environ.get("PGUSER", "postgres"), password=os.environ.get("PGPASSWORD", "test"),
        dbname=os.environ.get("PGDATABASE", "floathome"), connect_timeout=3)
except Exception as exc:  # no database: part 1 still counts
    print(f"insight SQL not run (no Postgres: {str(exc).splitlines()[0]})")
    conn = None

def run(sql):
    cur = conn.cursor()
    cur.execute(sql, {})          # a dict of no parameters: proves a stray % would have failed
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]

if conn is not None:
    ran = True
    by = {q["id"]: q["sql"] for q in qs}
    cur = conn.cursor()

    # A known state in a currency the Home seed does not use (CHF), undone at
    # the end. Payment g is g days x 10 old and costs 100 x g.
    #   1..4   last 30 days:   100, 200, 300, 400 = 1,000; no receipt on 1..3
    #   5..6   30 to 60 days:  still IN_REVIEW, as is 7 (65 days) and 3 newer
    #   a refund of 40 two days ago
    cur.execute("""
        INSERT INTO float_card_transactions (id, type, transacted_at, created_at, amount, currency, merchant_amount, merchant_currency,
                                             merchant_name, card_id, user_email, receipt_count, accounting_stage)
        SELECT 'sem-c' || g, 'CAPTURE', now() - (g * 7 || ' days')::interval, now() - (g * 7 || ' days')::interval,
               100.00 * g, 'CHF', CASE WHEN g <= 2 THEN 90.00 * g ELSE 100.00 * g END, CASE WHEN g <= 2 THEN 'EUR' ELSE 'CHF' END,
               'Example Merchant', 'sem-card-used', 'someone@example.com',
               CASE WHEN g <= 3 THEN 0 ELSE 1 END, CASE WHEN g >= 5 THEN 'IN_REVIEW' ELSE 'EXPORTED' END
        FROM generate_series(1, 4) g""")
    cur.execute("""
        INSERT INTO float_card_transactions (id, type, transacted_at, created_at, amount, currency, merchant_amount, merchant_currency,
                                             card_id, receipt_count, accounting_stage)
        VALUES ('sem-c5', 'CAPTURE', now() - interval '35 days', now() - interval '35 days', 10, 'CHF', 10, 'CHF', 'sem-card-used', 1, 'IN_REVIEW'),
               ('sem-c6', 'CAPTURE', now() - interval '45 days', now() - interval '45 days', 10, 'CHF', 10, 'CHF', 'sem-card-used', 1, 'IN_REVIEW'),
               ('sem-c7', 'CAPTURE', now() - interval '55 days', now() - interval '55 days', 10, 'CHF', 10, 'CHF', 'sem-card-used', 1, 'IN_REVIEW'),
               ('sem-c8', 'CAPTURE', now() - interval '65 days', now() - interval '65 days', 10, 'CHF', 10, 'CHF', 'sem-card-used', 1, 'IN_REVIEW'),
               ('sem-c9', 'CAPTURE', now() - interval '50 days', now() - interval '50 days', 10, 'CHF', 10, 'CHF', 'sem-card-used', 1, 'EXPORTED'),
               ('sem-r1', 'REFUND',  now() - interval '2 days',  now() - interval '2 days',  40, 'CHF', 40, 'CHF', 'sem-card-used', 0, 'IN_REVIEW')""")
    # Every card payment is also a ledger CAPTURE in Float; no card may read the ledger for spend.
    cur.execute("""INSERT INTO float_account_transactions (id, type, created_at, amount, currency)
                   SELECT 'sem-l-' || id, type, created_at, -amount, currency FROM float_card_transactions WHERE id LIKE 'sem-%'""")
    cur.execute("""
        INSERT INTO float_bills (id, status, due_date, amount, currency, payee_name, memo) VALUES
          ('sem-b1', 'PENDING_PAYMENT',  CURRENT_DATE - 10,  500, 'CHF', 'Example Supplier', 'Example memo'),
          ('sem-b2', 'PAYMENT_FAILED',   CURRENT_DATE - 3,   250, 'CHF', 'Example Supplier', NULL),
          ('sem-b3', 'PAID',             CURRENT_DATE - 20,  900, 'CHF', 'Example Supplier', NULL),
          ('sem-b4', 'PENDING_APPROVAL', CURRENT_DATE + 5,   700, 'CHF', 'Example Supplier', NULL),
          ('sem-b5', 'VOID',             CURRENT_DATE - 30,  100, 'CHF', 'Example Supplier', NULL),
          ('sem-b6', 'PENDING_PAYMENT',  CURRENT_DATE - 400, 100, 'CHF', 'Example Supplier', NULL)""")
    cur.execute("""
        INSERT INTO float_payments (id, payment_date, status, resource_type, amount, currency, failure_reason) VALUES
          ('sem-p1', CURRENT_DATE - 3,  'FAILED',   'BILL', 250, 'CHF', 'Example reason'),
          ('sem-p2', CURRENT_DATE - 8,  'REVERSED', 'BILL', 50,  'CHF', NULL),
          ('sem-p3', CURRENT_DATE - 5,  'SENT',     'BILL', 900, 'CHF', NULL),
          ('sem-p4', CURRENT_DATE - 45, 'FAILED',   'BILL', 75,  'CHF', NULL)""")
    cur.execute("""
        INSERT INTO float_reimbursements (id, title, approval_state, payment_status, marked_as_paid, amount, currency, created_at, approved_at) VALUES
          ('sem-e1', 'Example trip', 'PENDING',  'NOT_STARTED', false, 80,  'CHF', now() - interval '20 days', NULL),
          ('sem-e2', 'Example trip', 'APPROVED', 'NOT_STARTED', false, 120, 'CHF', now() - interval '40 days', now() - interval '21 days'),
          ('sem-e3', 'Example trip', 'APPROVED', 'SENT',        false, 300, 'CHF', now() - interval '40 days', now() - interval '30 days'),
          ('sem-e4', 'Example trip', 'PENDING',  'NOT_STARTED', false, 60,  'CHF', now() - interval '5 days',  NULL),
          ('sem-e5', 'Example trip', 'APPROVED', 'NOT_STARTED', true,  45,  'CHF', now() - interval '40 days', now() - interval '30 days'),
          ('sem-e6', 'Example trip', 'DECLINED', 'NOT_STARTED', false, 99,  'CHF', now() - interval '40 days', NULL)""")
    cur.execute("UPDATE float_cards SET synced_at = now()")
    cur.execute("""
        INSERT INTO float_cards (id, name, card_type, paused_state, activation_state, currency, created_at, synced_at) VALUES
          ('sem-card-used',   'Example card', 'VIRTUAL',  'ACTIVE', 'ACTIVE',     'CHF', now() - interval '200 days', now()),
          ('sem-card-idle',   'Example card', 'VIRTUAL',  'ACTIVE', 'ACTIVE',     'CHF', now() - interval '200 days', now()),
          ('sem-card-idle2',  'Example card', 'PHYSICAL', 'ACTIVE', 'ACTIVE',     'CHF', now() - interval '120 days', now()),
          ('sem-card-new',    'Example card', 'VIRTUAL',  'ACTIVE', 'ACTIVE',     'CHF', now() - interval '20 days',  now()),
          ('sem-card-paused', 'Example card', 'VIRTUAL',  'PAUSED', 'ACTIVE',     'CHF', now() - interval '200 days', now()),
          ('sem-card-closed', 'Example card', 'VIRTUAL',  'ACTIVE', 'TERMINATED', 'CHF', now() - interval '200 days', now()),
          ('sem-card-gone',   'Example card', 'VIRTUAL',  'ACTIVE', 'ACTIVE',     'CHF', now() - interval '200 days', now() - interval '9 days')""")
    cur.execute("DELETE FROM float_sync_state WHERE key = 'last_sync'")
    cur.execute("""INSERT INTO float_sync_state (key, value) VALUES ('last_sync',
                   jsonb_build_object('at', (now() - interval '3 days')::text, 'errors', jsonb_build_object('bills', 'HTTP 403', 'payments', 'HTTP 403')))""")

    for qid, sql in by.items():
        try:
            rows = run(sql)
        except Exception as exc:
            check(f"{qid}: runs as written", False, str(exc).splitlines()[0]); conn.rollback(); continue
        texty = [k for r in rows for k, v in r.items() if isinstance(v, str) and len(v) > 20]
        check(f"{qid}: returns no long text", not texty, texty)
        leaked = [v for r in rows for v in r.values() if isinstance(v, str) and "xample" in v]
        check(f"{qid}: returns nothing that was typed by a person", not leaked, leaked)

    def row(qid, currency="CHF"):
        return next((r for r in run(by[qid]) if r.get("currency") == currency), None)

    r = row("payments_without_receipt")
    check("no receipt: 3 payments worth 600, the refund left out",
          r and r["payments_missing_receipt"] == 3 and float(r["amount"]) == 600.0, r)
    r = row("payments_stuck_in_review")
    check("in review: the 3 between 30 and 60 days old, not the older or the exported one",
          r and r["payments_in_review"] == 3 and float(r["amount"]) == 30.0, r)
    r = row("bills_overdue")
    check("overdue bills: 2 worth 750, 10 days at most; paid, void, not yet due and ancient left out",
          r and r["bills_overdue"] == 2 and float(r["amount"]) == 750.0 and r["most_days_overdue"] == 10, r)
    r = row("payments_failed")
    check("failed payments: 2 worth 300 in the last 30 days", r and r["payments_failed"] == 2 and float(r["amount"]) == 300.0, r)
    r = row("reimbursements_waiting")
    check("reimbursements: 1 unapproved and 1 approved but unpaid, worth 200",
          r and r["waiting_for_approval"] == 1 and r["approved_not_paid"] == 1 and float(r["amount"]) == 200.0, r)
    r = row("spending_jump")
    check("spending jump: 960 in 30 days (refund taken off) against a usual 16.67, the ledger copy not counted",
          r and float(r["last_30_days"]) == 960.0 and abs(float(r["usual_30_days"]) - 16.67) < 0.01, r)
    check("foreign currency: quiet below five payments", row("foreign_currency_spend") is None, row("foreign_currency_spend"))
    cur.execute("""INSERT INTO float_card_transactions (id, type, transacted_at, amount, currency, merchant_amount, merchant_currency, receipt_count)
                   SELECT 'sem-f' || g, 'CAPTURE', now() - interval '3 days', 100, 'CHF', 110, 'USD', 1 FROM generate_series(1, 3) g""")
    r = row("foreign_currency_spend")
    check("foreign currency: 5 payments worth 600 in 2 other currencies, 44.4 of every 100 spent",
          r and r["payments_converted"] == 5 and float(r["amount"]) == 600.0 and r["other_currencies"] == 2
          and float(r["share_of_spend"]) == 44.4, r)
    r = row("cards_unused")
    check("unused cards: the 2 idle ones; new, paused, closed, used and no-longer-listed left out",
          r and r["cards_unused"] == 2 and r["virtual"] == 1 and r["physical"] == 1, r)
    r = run(by["sync_incomplete"])
    check("sync incomplete: two kinds of data failed", len(r) == 1 and r[0]["kinds_of_data_failed"] == 2, r)
    r = run(by["sync_stopped"])
    check("sync stopped: fires at three days", len(r) == 1 and float(r[0]["days_ago"]) == 3.0, r)
    cur.execute("UPDATE float_sync_state SET value = jsonb_build_object('at', now()::text, 'errors', '{}'::jsonb) WHERE key = 'last_sync'")
    check("sync stopped: quiet after a fresh sync", run(by["sync_stopped"]) == [])
    check("sync incomplete: quiet when nothing failed", run(by["sync_incomplete"]) == [])

    # No data at all: every card is quiet, none errors.
    for t in declared:
        cur.execute(f"DELETE FROM {t}")
    for qid, sql in by.items():
        try:
            check(f"{qid}: quiet on an empty install", run(sql) == [])
        except Exception as exc:
            check(f"{qid}: runs on an empty install", False, str(exc).splitlines()[0]); conn.rollback()
    conn.rollback()

if fails:
    print(f"FAILED {len(fails)} check(s):")
    for f in fails: print("  -", f)
    sys.exit(1)
print("semantics: all checks passed" + ("" if ran else " (part 1 only)"))
