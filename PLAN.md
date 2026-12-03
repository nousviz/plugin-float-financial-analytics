# PLAN.md

The SOP for this plugin. Every change goes through these gates **before** code is written:

1. **Ticket** — what's broken / what's missing, with specific evidence
2. **Plan** — 3-5 lines of how
3. **Test plan** — what success looks like (operator-visible checks — see `docs/11-verification-spec.md` in the parent guide for the template)
4. **CHANGELOG stub** — draft the user-facing entry

If any gate is missing, you don't have permission to write code. Same applies to Claude Code — it refuses without these gates filled in.

For a brand-new plugin: walk through the eight intake questions in `docs/00-conversation-starter.md` (parent guide) before filling in the v0.1.0 ticket below. The intake answers BECOME the ticket + plan + test plan.

Reference: see `docs/08-sop-and-discipline.md` in the parent `nousviz-plugin-authoring` guide.

---

## Implementation phases

### v0.1.0 — Float spend, ledger, bills and reimbursements (read-only)

**Ticket.** John wants his Float Financial (floatfinancial.com) data inside NousViz: card spend, the account ledger, bills + payments, and reimbursements, on one consolidated Overview. No plugin exists yet.

Evidence and API facts, all taken from the vendored spec `docs-float-api/float-openapi-v1.json` (fetched 2026-09-27 from the public `GET https://api.floatfinancial.com/v1/openapi`, 51 paths, OpenAPI 3.1):
- Auth: `Authorization: Bearer <token>` (securityScheme `bearerToken`).
- Lists: `?page=<1-based>&page_size=<=1000>&created_at__gte=<ISO>&created_at__lte=<ISO>&order_by=created_at|-created_at`. Rows live under `items`. `pages`/`count` are present on most lists but **absent** on `/v1/account-transactions` and `/v1/payments`, so paging stops on a short page.
- Money is `{value: int, currency}` with `value` in the currency's **smallest unit** (MoneyValueSchema).
- The only server-side filter is `created_at`. Status changes on older rows (review, export, payment) are only picked up by re-reading them.
- No documented rate limit and no 429 in the spec's error codes.

**Intake answers (2026-09-27).**
1. Source: Float Public API v1, `https://api.floatfinancial.com`.
2. Credentials: one API token (secret). John has one.
3. Rows: card transactions, account transactions, bills, payments, reimbursements, plus reference data (accounts, cards, users, teams, vendors).
4. See: one consolidated Overview (see [[feedback_consolidated_overview]]).
5. Do: read only. No PATCH/POST calls to Float.
6. Freshness: every 6 hours, re-reading the last 60 days each run.
7. Visibility: fully_private.
8. Success: numbers match Float's own spend screens for the same month and currency.
Multi-currency account: amounts are never summed across currencies.

**Plan.**
1. `src/float_financial_analytics_client.py`: requests-only client. Bearer auth, page loop (stops on a short page or at `pages`), retry on 429/5xx with Retry-After, and the token scrubbed from errors.
2. Migration `001_float_core.sql` (+ `_down`): one table per dataset, with typed columns for the dashboard, `amount_minor` + `currency` + a derived `amount` (major units via ISO-4217 exponent), and `raw JSONB` so new fields need no resync. Also `float_account_balance_daily` (one balance snapshot per account per day) and `float_sync_state`.
3. Sync: reference tables are fully refreshed each run. Transactional datasets pull full history on the first run (`history_days`, default 730), then `created_at >= now - resync_days` (default 60). Raising `history_days` later triggers a one-off backfill.
4. Routes: `/health-check`, `/test-connection` (GET `/v1/accounts?page_size=1`, reporting 401/403 plainly) and `/sync-now`, all behind `_require_analyst`.
5. Overview: TrendCards per currency, a `FloatMonthlyBars` grouped-by-currency widget, DataTables (accounts, top merchants, spend by team/category/user, needs-attention, recent transactions, bills due, reimbursements pending).

**Test plan.**
- [ ] `scripts/smoke-test.sh` and `scripts/preflight.sh` pass; widget hygiene greps: ReactCurrentDispatcher 0, `/api/widget-runtime/` >= 2, `from "react"` 0.
- [ ] Offline: mapper unit check over sample payloads built from the spec (money exponent: CAD 12345 → 123.45, JPY 500 → 500, KWD 1234 → 1.234).
- [ ] Install on NousViz → Trust → the Settings form shows "API token" masked.
- [ ] A wrong token → Test connection toast says the token was rejected (401/403), and no token text appears in the toast or logs.
- [ ] Correct token → Test connection OK → Run sync completes; job_runs details show per-dataset row counts.
- [ ] Overview: one TrendCard per currency. Last full month's card spend for CAD matches Float's Spend screen for that month (CAPTURE minus REFUND).
- [ ] Account balances table matches Float's Accounts page.
- [ ] Second sync: row counts stable (upsert, no duplicates); a transaction reviewed in Float since the last run shows its new review status.
- [ ] `git ls-remote --tags origin` shows v0.1.0 and `plugin.yaml` version matches.

**VERIFY against a live account before trusting numbers:** the sign of account-transaction `total.value` (debits negative, or always positive plus type?); whether a REFUND card transaction's `total.value` is negative or positive; which API token scopes Float requires.

**CHANGELOG stub.** See `CHANGELOG.md` [Unreleased].

**Status (2026-09-27).** Built and verified offline, NOT yet pushed, tagged or installed. The offline harness (stub SDK + fake Float API serving spec-shaped pages + a throwaway Postgres 16) passed:
- money exponent (CAD/JPY/KWD); per-currency sums match the source exactly
- paging across 3 pages; endpoints without `pages`/`count` stop on a short page
- 1st run backfills, 2nd run re-reads only the 60-day window with stable row counts and picks up a status change; raising `history_days` backfills the gap
- all 23 Overview queries execute; up/down migrations clean, up is idempotent
- token scrubbed from errors; 401 gives a clear message; 429 is retried; a 403 on one dataset is recorded and the rest still sync
Bug found and fixed by the harness: psycopg2 decodes JSONB, so a bare JSON string in sync state was double-decoded. State is now stored as an object.
Remaining: the three VERIFY items above need a live Float account.

---

<!--
Template for subsequent versions — copy-paste and fill in:

### vX.Y.Z — <one-line summary>

**Ticket.** What's broken / what's missing. Cite specific evidence (error
message, log entry, file:line). Why this needs fixing now vs later.

**Plan.**
1. First step.
2. Second step.

**Test plan.** Use the template from `docs/11-verification-spec.md`. The
full template covers install, settings, configure/test/sync, dashboards,
custom-widget interactions, update flow, and "what the operator should
NOT see." For a small change, include just the sections affected.

- [ ] `git ls-remote --tags origin` shows the new tag (not just local)
- [ ] `plugin.yaml` `version:` matches the tag
- [ ] `scripts/smoke-test.sh` passes
- [ ] `scripts/preflight.sh` passes
- [ ] Operator-visible check 1 (specific to this version's change)
- [ ] Operator-visible check 2
- [ ] No regression on X
- [ ] No browser console errors

**CHANGELOG stub.**
\```
### Fixed/Added/Changed — vX.Y.Z: <summary>
- Bullet 1
\```
-->

---

### v0.2.0 — Home tab, on the design of the Wise plugin

**Ticket.** The plugin has one tab: a long declarative Overview of tiles,
charts and tables. It cannot be searched or filtered, a transaction cannot
be opened, and nothing on it says what needs doing. John's Wise plugin has a
Home tab that does all of that (balances with their trend, twelve months of
money in and out, a "needs attention" panel whose items filter the list, a
searchable transaction list with a detail panel), and he has asked for Float
to follow the same design (2026-12-03).

Evidence from a live install, counts only: 147 card transactions since June
2026, every one with no receipt and every one still at the accounting stage
IN_REVIEW; 184 ledger entries of five types; four accounts (a DEBIT and a
CREDIT account in each of two currencies) with 68 daily balance snapshots
each; card spend billed in one currency at merchants charging in three. The
Overview shows "missing receipts" as a count on a tile, with no way to see
which.

What differs from Wise, and why:
- **One currency at a time.** Wise converts everything to a reporting
  currency with rates it syncs. Float has no rate feed, and this plugin's
  rule is that amounts are never added across currencies. So the page has a
  currency switch and every total on it is in that one currency. The account
  cards show every account, each in its own currency.
- **Two sources, one list.** Card transactions and the account ledger are
  separate tables that overlap: every card CAPTURE and REFUND is also a
  ledger entry. The list takes card payments from the card table (it has the
  merchant, card, person, receipt and review fields) and everything else
  from the ledger, so nothing is counted twice.
- **Conversions.** An FX transfer is two ledger entries, one per currency.
  Each shows on its own currency's page as "converted in" or "converted
  out", and neither counts as money in or money out.

**Plan.**
1. `src/float_financial_analytics_home.py`: SQL builders only, no SDK import,
   so they can be run against a plain Postgres by a test. One `movements`
   definition (card payments, refunds, other money in, other money out,
   conversions) used by every query.
2. Routes `GET /home?currency=` and `GET /transactions` (search, kind,
   period, flags, who, paging), behind the analyst check.
3. Widget `FloatHome`: currency switch; a summary strip; a card per account
   with its 90-day line; twelve months of money in and out; needs attention
   (no receipt, still in review, charged in another currency), each item
   filtering the list; where the money goes, switchable between merchant,
   category, person and card; the transaction list with search, filters and
   a detail panel that links to the transaction in Float.
4. Home becomes the first tab; the Overview stays as the second.
5. `tests/`: this plugin has none. Add the Home queries against a real
   Postgres with an invented seed.
6. A LICENSE file: the manifest says MIT and the repo has none.

Not in this ticket (next, in this order): privacy mode, the semantic layer
(the plugin scores 0 of 100), onboarding.

**Test plan.**

- [ ] `tests/test_home_sql.py` passes against a throwaway Postgres: a card
      payment appears once although it is also in the ledger; refunds reduce
      spend; conversions appear on each currency's page and in neither
      total; every filter, the search, paging; totals against a direct sum;
      the attention counts; each breakdown; account trends; an empty install.
- [ ] `scripts/smoke-test.sh`, `validate-manifest.py` and `preflight.sh`
      pass; widget typecheck, build and bundle hygiene pass.
- [ ] The widget driven in a browser against the test database at desktop
      and phone width, with no console errors.
- [ ] No real merchant, person, card or amount in any file.
- [ ] `git ls-remote --tags origin` shows `v0.2.0`; `plugin.yaml` matches.
- [ ] Operator: Home is the first tab and opens with the account cards. The
      spend figure for last month matches Float's own screen.
- [ ] Operator: clicking "have no receipt" filters the list to those
      payments; search finds a merchant by part of its name; clicking a row
      opens its details with a working "Open in Float" link.
- [ ] Operator: the currency switch changes every total. The Overview tab is
      unchanged. No browser console errors.

**CHANGELOG stub.** In `CHANGELOG.md` under `[0.2.0]`.

### v0.3.0 — Say what the data means (semantic layer)

**Ticket.** The plugin stores twelve tables and describes none of them. The
authoring kit's `scripts/semantic-score.py` gives it 0 of 100: no
`datasets:` block, no `semantics.yaml`, no insight cards, no eval
questions. An agent asked "how much did we spend last month" has to guess
from column names, and this data has traps a guess walks straight into:

- **Every card payment is stored twice.** Float lists it as a card
  transaction and again as a `CAPTURE` (or `REFUND`) entry in the account
  ledger. Adding the two tables together doubles card spend. The Home tab
  avoids it (v0.2.0); nothing tells an agent to.
- **Amounts are in several currencies** and Float gives no exchange rates.
  A plain `SUM(amount)` adds dollars of two kinds together.
- **A conversion is two ledger entries**, one per currency, and is neither
  money in nor money out.
- **Rows change after they are written.** Review, export and payment status
  move for weeks; the sync re-reads the last 60 days to follow them, so
  `synced_at` is not a date anything happened.
- **The balance history starts at install** and cannot be backfilled.
- **Names and emails of staff** are in most tables.

John asked for the Wise plugin's semantic features on Float (2026-12-03).
Wise v0.5.0 is the model: `datasets:` in the manifest, `semantics.yaml`,
`insights.yaml`, `evals/questions.yaml`, and a test that keeps them
complete.

**Plan.**
1. `plugin.yaml` `datasets:`: label, type and description for all twelve
   tables; fact tables get a second paragraph for agents (what one row is,
   what is safe to add up, how to join).
2. `semantics.yaml`: every column the migration creates; the metrics the
   Home tab calculates, with formulas that match
   `src/float_financial_analytics_home.py`; entities, rules, glossary,
   what is sensitive, what is not in this data; and `user_context`, the
   fields only the account holder can fill in (receipt, accounting code,
   bill memo).
3. `insights.yaml`: cards for the host's Insights page. Counts, amounts,
   currencies and dates only: never a merchant, a person or an email. One
   row per currency. No percent sign in the SQL.
4. `evals/questions.yaml`: questions an agent should get right from the
   layer, with the points a good answer makes.
5. `tests/test_semantics.py`: every created column described, nothing
   described that does not exist, every table in `datasets:`, every insight
   run as written on Postgres against a known state and against an empty
   install.

No migration, no route, no widget change: nothing on the Home or Overview
tab changes.

Not in this ticket (next, in this order): privacy mode, onboarding.

**Test plan.**

- [ ] `tests/test_semantics.py` passes, both parts, against a throwaway
      Postgres; `tests/test_home_sql.py` still passes.
- [ ] The kit's `semantic-score.py` scores the plugin well above 0 and
      reports no missing column.
- [ ] `scripts/smoke-test.sh`, `validate-manifest.py` and `preflight.sh`
      pass.
- [ ] No real merchant, person, card, email or amount in any file.
- [ ] `git ls-remote --tags origin` shows `v0.3.0`; `plugin.yaml` matches.
- [ ] Operator: after Update, Home and Overview look and behave as before.
- [ ] Operator: the host's Insights page lists this plugin's cards, and a
      card that fires shows counts and amounts, never a name.
- [ ] Operator: the data catalog shows a description on each Float table.

**CHANGELOG stub.** In `CHANGELOG.md` under `[0.3.0]`.

### v0.4.0 — Export to CSV

**Ticket.** Nothing in the plugin can be taken out of it. The Home tab shows
every transaction, searchable and filterable, but the only way to hand that
list to an accountant is to copy it off the screen 50 rows at a time. John
asked for a CSV export on this plugin and on the Wise plugin (2026-12-03):
"people sometimes need CSV data, especially accountants".

What an accountant needs from a file, and what the page does not give:
- **Every row of the match**, not the first page.
- **One row per movement**, with the same rule as the page: a card payment
  appears once although Float lists it twice.
- **A signed amount and its currency on every row**, so a file with two
  currencies in it is still safe to total per currency.
- **The paperwork columns**: receipts, accounting stage, vendor, GL code.
- **Bills, payments and reimbursements** as files of their own.
- A file **Excel opens correctly**: UTF-8 with a byte-order mark, one
  header row, ISO dates, plain decimal amounts.

One risk to design out: a merchant name or a memo that starts with `=`, `+`,
`-` or `@` is run as a formula by Excel when the file is opened ("CSV
injection"). Text cells that start that way are written with a leading
apostrophe.

**Plan.**
1. `src/float_financial_analytics_export.py`: SQL builders and the CSV
   writer, no SDK import, so they run in a test against a plain Postgres.
   Four exports: `transactions` (the Home list, same filters, one currency
   or all), `bills`, `payments`, `reimbursements`.
2. `src/float_financial_analytics_home.py`: the list's filter becomes one
   shared function, so the export cannot drift from what the page shows.
3. Route `GET /export?what=…` behind the same sign-in check as the page,
   answering `text/csv` as an attachment, never cached, capped at 100,000
   rows with a header that says when the cap was hit. Each export is
   written to the plugin's log (what, how many rows), not its contents.
4. Widget: an **Export CSV** button on the transaction list. "These
   transactions" takes the filters on screen; the other entries are the
   same filters in every currency, and bills, payments and reimbursements
   for the chosen period.
5. `tests/test_export.py` against a real Postgres.

**Test plan.**

- [ ] `tests/test_export.py` passes: the file has exactly the rows the list
      counts, for every filter; the signed amounts add up to the list's net;
      a card payment is one row; all currencies; bills with what was paid;
      a cell starting with `=` is neutralised; the file parses back with a
      CSV reader; BOM and CRLF; an empty install gives a header row only;
      the row cap.
- [ ] `tests/test_home_sql.py` and `tests/test_semantics.py` still pass.
- [ ] The widget driven in a browser against the test database: the menu
      opens, each entry downloads a file with the expected name and rows,
      at desktop and phone width, with no console errors.
- [ ] `scripts/smoke-test.sh`, `validate-manifest.py` and `preflight.sh`
      pass; widget typecheck, build and bundle hygiene pass.
- [ ] No real merchant, person, card or amount in any file.
- [ ] `git ls-remote --tags origin` shows `v0.4.0`; `plugin.yaml` matches.
- [ ] Operator: on Home, filter to "No receipt", press Export CSV → These
      transactions. The file opens in Excel or Google Sheets with one row
      per payment on screen, the same count as the list shows.
- [ ] Operator: Export CSV → Bills gives every bill in the period with its
      status and what has been paid.
- [ ] Operator: no browser console errors; Home and Overview otherwise
      unchanged.

**CHANGELOG stub.** In `CHANGELOG.md` under `[0.4.0]`.
