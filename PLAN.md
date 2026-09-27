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