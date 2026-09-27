# Changelog

All notable changes to this plugin are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
