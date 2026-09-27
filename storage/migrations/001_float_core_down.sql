-- 001_float_core_down.sql — down companion to 001_float_core.sql.
-- Run by core on "Uninstall with Remove data" (reverse-lex order). The name
-- must stay <NNN>_<base>_down.sql to match the up file (G-32). Indexes go
-- with their tables.

DROP TABLE IF EXISTS float_sync_state;
DROP TABLE IF EXISTS float_vendors;
DROP TABLE IF EXISTS float_teams;
DROP TABLE IF EXISTS float_users;
DROP TABLE IF EXISTS float_cards;
DROP TABLE IF EXISTS float_account_balance_daily;
DROP TABLE IF EXISTS float_accounts;
DROP TABLE IF EXISTS float_reimbursements;
DROP TABLE IF EXISTS float_payments;
DROP TABLE IF EXISTS float_bills;
DROP TABLE IF EXISTS float_account_transactions;
DROP TABLE IF EXISTS float_card_transactions;
