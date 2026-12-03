# Changelog

All notable changes to this plugin are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.0] — Export to CSV

### Added

- **Export CSV** on the Home tab's transaction list.
  - **These transactions** downloads exactly what the filters on screen
    match: every row, not just the first page.
  - **Same filters, all currencies** does the same across every currency,
    with the currency on each row.
  - **Bills**, **Payments** and **Reimbursements** download as files of
    their own for the chosen period.
- Files open correctly in Excel and Google Sheets: one header row, ISO
  dates, plain decimal amounts, a signed amount on every row (money in is
  positive, money out is negative) and the currency next to it.
- The transaction file carries the paperwork columns an accountant asks for:
  receipts, accounting stage, review, vendor and GL code.
- A cell that would be run as a formula by a spreadsheet (text starting with
  `=`, `+`, `-` or `@`) is written with a leading apostrophe.
- Each export is noted in the plugin's log: what was exported and how many
  rows, never the contents.

### Fixed

- On a phone the Home tab was wider than the screen, so the whole page
  scrolled sideways. The transaction table now scrolls inside its own panel.

## [0.3.0] — What the data means

Nothing on the Home or Overview tab changes. This release describes the data
so that reports, the Insights page and agents read it correctly.

### Added

- **A description of every table and every column**, with the rules that
  keep totals right: a card payment is in two tables and must be counted
  once, amounts are never added across currencies, a conversion is neither
  money in nor money out.
- **Ten insight cards** on the host's Insights page: card payments with no
  receipt, payments the books have not finished with, bills past their due
  date, payments that did not go through, employees waiting to be paid
  back, card spend well above the usual, payments charged in another
  currency, cards that can spend and are not used, a sync that could not
  read everything, a sync that has stopped. Cards show counts, amounts and
  dates per currency, never a merchant, a person or a memo.
- **What only you can add.** The layer names the four things that explain a
  payment and that only people at the company can fill in, all of them in
  Float: a receipt, an accounting code, a vendor, a memo on a bill.
- **Twelve eval questions** an agent should answer correctly from this data.
- A test that fails when a column is added and not described, and that runs
  every insight card against a real Postgres.

The authoring kit's semantic score goes from 0 to 100 of 100.

## [0.2.0] — Home tab

A new first tab, built on the design of the Wise plugin's Home.

### Added

- **Home.** One page that answers where the money is and what moved:
  - a card for every account with its balance and a line for the last 90
    days;
  - card spend, money in, other money out and conversions for the last 30
    days, with spend compared against the 30 days before;
  - twelve months of money in and out;
  - **needs attention**: payments with no receipt, payments still in review,
    payments charged in another currency. Click one and the list below shows
    exactly those;
  - where the money goes, by merchant, category, person or card;
  - **every transaction in one list**, with search, a period switch, type and
    filter buttons, and a details panel with a link that opens the
    transaction in Float.
- **One currency at a time.** A switch at the top chooses the currency; every
  total on the page is in that currency, because Float gives no exchange
  rates and amounts are never added across currencies. The account cards
  always show every account.
- **Card payments are counted once.** Float lists each card payment in two
  places, the card transactions and the account ledger. The list takes card
  payments from the first and everything else from the second.
- A LICENSE file (MIT, as the manifest already said).

### Changed

- The Overview is now the second tab.

### Fixed

- The store module can be imported on its own. It relied on the sync script
  or the routes having set up the import path first, which the authoring
  kit's smoke test does not do. The installed plugin was not affected.

---

## [0.1.0] — 2026-09-27 — Float Financial Analytics (read-only)

### Added
- Connects to the Float Public API with one API token (stored encrypted).
- Syncs card transactions, account transactions, bills, payments and reimbursements every 6 hours. The first run pulls up to 2 years; later runs re-read the last 60 days so status changes are caught.
- Reference data: accounts (with a daily balance snapshot), cards, users, teams and vendors.
- One Overview: spend trend cards per currency, monthly spend by currency, account balances, top merchants, spend by team, category and person, bills due, reimbursements pending, and transactions needing attention.
- Read-only: the plugin never changes anything in Float. Amounts are never added across currencies.

### Plugin author release checklist (every release)

1. Bump `version:` in `plugin.yaml` to match this CHANGELOG entry's heading.
2. Commit code: `git commit -m "feat/fix: ..."`.
3. Push code: `git push origin main`.
4. **Tag the release**: `git tag -a v0.1.0 -m "v0.1.0 — ..."`.
5. **Push the tag**: `git push origin v0.1.0`. (`git push` alone doesn't push tags.)
6. Only then tell operators to install / Update.

NousViz pulls the latest semver tag — without step 4+5, install fails with `Plugin not found at tag vX.Y.Z`.

### Operator workflow on first install

- Install plugin → click **Trust this plugin** when the consent banner appears → hard-refresh the page once.
- Configure credentials on the Settings tab → click **Test connection** → click **Run sync**.
- Setup checklist guides you through the four steps; once all four are checked, the plugin is fully operational.
