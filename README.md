# float-financial-analytics

A NousViz plugin that brings your Float Financial (floatfinancial.com) spend data into NousViz: card spend, the account ledger, bills and payments, and reimbursements, on one read-only Overview.

---

## Home

The first tab. One page for where the money is and what moved, on the same
design as the Wise plugin's Home.

- **Accounts** — a card for every account, each in its own currency, with a
  line for the last 90 days.
- **The last 30 days** — card spend (and how it compares with the 30 days
  before), money in, other money out, and conversions.
- **Money in and out, 12 months**.
- **Needs attention** — card payments with no receipt, still in review, or
  charged in another currency. Click one and the list shows exactly those.
- **Where the money goes** — card spend by merchant, category, person or card.
- **Transactions** — every movement in one list, with search, a period
  switch, type and filter buttons, and a details panel that links to the
  transaction in Float.

Two rules behind it:

- **One currency at a time.** Float gives no exchange rates and this plugin
  never adds amounts across currencies. The switch at the top picks the
  currency every total is in.
- **A card payment is counted once.** Float lists each one twice, in the card
  transactions and in the account ledger. The list takes card payments from
  the first and everything else (top-ups, interest, withdrawals, bill
  payments, conversions) from the second. A conversion appears on each
  currency's page and counts as neither money in nor money out.

## Export to CSV

**Export CSV** on the Home tab's transaction list downloads a file a
spreadsheet opens directly.

| Entry | What is in the file |
|---|---|
| These transactions | Exactly what the search, type, filter and period on screen match, in the chosen currency. Every row, not just the first page. |
| Same filters, every currency | The same, across every currency. |
| Bills | Every bill in the period, with what has been paid on it so far. |
| Payments on bills and reimbursements | Every payment in the period, with what it was for and to whom. |
| Reimbursements | Every reimbursement report in the period. |

- One header row, ISO dates (UTC), plain decimal amounts. In the transaction
  file the amount is signed: money in is positive, money out is negative.
- Every row names its currency. A file can hold several; total per currency,
  never across.
- The transaction file has the paperwork columns: receipts, accounting
  stage, review, vendor and GL code.
- A text cell that a spreadsheet would run as a formula (one that starts
  with `=`, `+`, `-` or `@`) is written with a leading apostrophe.
- A file stops at 100,000 rows and says so; narrow the period to get the
  rest.
- Each export is noted in the plugin's log (what, how many rows), never its
  contents.

## What this plugin does

Every 6 hours it reads the [Float Public API](https://docs.floatfinancial.com) with one API token and stores the results in Postgres:

- **Card transactions**: merchant, category, card, person, team, receipts, review, compliance and accounting stage
- **Account transactions**: top-ups, withdrawals, cashback, interest, FX and bill-pay movements
- **Bills and payments**: status, payee, due date and amount
- **Reimbursements**: approval and payment state
- **Reference data**: accounts (with a daily balance snapshot), cards, users, teams and vendors

It is **read-only**: it only issues GET requests and never changes anything in Float. It is also **multi-currency safe**: amounts are stored in Float's exact minor units (`*_minor`) plus a major-unit `amount`, and every total is grouped by currency.

---

## Setup

1. **Install** via NousViz's "Install from Git" flow with `git@github.com:statsdroneadmin/plugin-float-financial-analytics.git` (needs a per-repo deploy key, see below).
2. **Trust frontend**: click "Trust this plugin" when the banner appears, then hard-refresh.
3. **Save your Float API token** on the Settings tab.
4. **Test connection**: shows how many Float accounts the token can see.
5. **Run sync**: the first run pulls up to `history_days` (default 730) of history.

| Setting | Default | Meaning |
|---|---|---|
| `api_token` | (required) | Float API token. Stored encrypted. |
| `history_days` | 730 | How far back the first sync goes. Raising it later backfills the gap on the next run. |
| `resync_days` | 60 | Float can only filter by creation date, so each run re-reads this many recent days to catch review, export and payment changes. |

---

## Overview tab

- Counts that need action: missing receipts, in review, not compliant, overdue or soon-due bills, reimbursements awaiting approval
- Trend cards per currency: net card spend, payments sent, reimbursements submitted
- 24-month net card spend, one chart per currency
- Float account balances
- Spend by merchant, category, team and person (last 90 days)
- Transactions needing attention, unpaid bills, open reimbursements, ledger by movement type, cards, recent transactions

**Net card spend** = CAPTURE minus REFUND, using `ABS()` so the result is right whichever sign Float puts on refunds.

---

## Data

| Table | Source | Refresh |
|---|---|---|
| `float_card_transactions` | `/v1/card-transactions` | window on `created_at` |
| `float_account_transactions` | `/v1/account-transactions` | window on `created_at` |
| `float_bills` | `/v1/bills` | window on `created_at` |
| `float_payments` | `/v1/payments` | window on `created_at` |
| `float_reimbursements` | `/v1/reimbursements` | window on `created_at` |
| `float_accounts`, `float_cards`, `float_users`, `float_teams`, `float_vendors` | matching `/v1/*` list | full re-read |
| `float_account_balance_daily` | copied from `float_accounts` | one row per account per day, starting at install |
| `float_sync_state` | plugin | backfill watermarks + last run summary |

Every table keeps the full API record in `raw` (JSONB). The sync is idempotent (upsert on Float's id). A dataset the token can't read is recorded in the run's `errors` and the rest still sync.

The API contract is Float's own OpenAPI document, which Float serves publicly at `GET https://api.floatfinancial.com/v1/openapi`; its guides are at https://docs.floatfinancial.com. The plugin was written against the copy fetched on 2026-09-27. Float's documents are Float's and are not copied into this repository.

---

## Operator runbook

### Deploy key (one per plugin)

NousViz core v0.9.5.9 (ticket B204) requires a per-repo deploy key. A single `github.com`-wide key no longer works — each plugin's repo needs its own entry registered against the exact `repo_url` (e.g. `git@github.com:<your-org>/plugin-example.git`).

Set this up via **Settings → Deploy Keys → Add deploy key** in the NousViz admin UI. Paste the private key, set the repo URL exactly, click the row's **Test** button to confirm. If you skip this step or use a key registered for a different repo, the install / update flow fails with `Permission denied (publickey)` and a `/system/logs` entry pointing you here.

Full walkthrough: see `docs/12-installing-on-nousviz.md` Step 1 in the [nousviz-plugin-authoring](https://github.com/nousviz/nousviz-plugin-authoring) guide.

### When something goes wrong

| Symptom | Where to look |
|---|---|
| Setup checklist stuck at N/4 | Each item maps to a predicate — see `plugin.yaml`'s `setup_checklist` block. Cross-reference `docs/appendix-gotchas.md G-6` in the parent guide. |
| Plugin install fails | `/system/logs?source=plugin_install` (since core v0.9.5.9 / B203). Look for `[float-financial-analytics]` prefix on log lines. |
| Plugin update / "Check for updates" fails | `/system/logs?source=plugin_update`. Common cause: missing per-repo deploy key (B204 — see above). |
| Sync fails | `/system/logs?source=sync&plugin_id=float-financial-analytics` |
| Action button shows error toast | Read the toast text — it includes the exception class. Full traceback at `/system/logs?source=plugin_route` |
| Hook (install / on_install / on_uninstall) failed | `/system/logs?source=plugin_install` or `?source=plugin_uninstall` (since core v0.9.5.9 / B203). |
| Custom widget shows placeholder card | Trust the plugin or hard-refresh. If still broken, browser console has the error |

---

## Development

```bash
# One-time setup (only if you ship a custom widget)
cd widget && npm install

# Make changes, then rebuild widget
cd widget && ./build.sh

# Quick "did the code work?" check (no NousViz core checkout needed)
/path/to/nousviz-plugin-authoring/scripts/smoke-test.sh

# Pre-tag release-readiness (security audit + bundle hygiene)
/path/to/nousviz-plugin-authoring/scripts/preflight.sh

# Commit + tag + push
git add -A && git commit -m "feat: ..."
git tag -a v0.1.1 -m "v0.1.1 — ..."
git push origin main && git push origin v0.1.1
```

The version in `plugin.yaml` and the git tag must match.

You don't need a local NousViz core checkout to develop this plugin — the install-time validator on your NousViz instance catches manifest and import errors. See `docs/01-getting-started.md` "Two paths to choose between" in the parent guide for the rare cases where a checkout helps.

---

## Updating

Operators update by clicking **Update** on the plugin's Settings page. NousViz pulls the latest `v*` tag and runs migrations. If `frontend.components` changed, the operator must re-trust the plugin.

Update notes go in `CHANGELOG.md` per release. The first line under each version's heading is what operators see.
