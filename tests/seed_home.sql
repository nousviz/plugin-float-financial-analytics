-- tests/seed_home.sql — invented data for the Home tab's queries.
--
-- Everything is relative to now(), so the 30-day and 12-month windows always
-- hold the same rows. Every name, address and amount is made up.
--
-- Two currencies. In CAD:
--   8 card payments in the last 30 days (5 at Northwind Cloud, 3 at Juniper
--   Air), 2 between 30 and 60 days ago, 1 about 200 days ago and 1 about
--   400 days ago (outside 12 months); one refund; one top-up; one interest
--   line; one bank withdrawal; the CREDIT half of a conversion.
-- In USD: one card payment, one top-up, the DEBIT half of the conversion.
-- Every card payment and the refund also appear in the ledger as CAPTURE or
-- REFUND rows, as they do in Float. Those ledger rows must never be counted.

INSERT INTO float_accounts (id, type, currency, balance_minor, balance) VALUES
  ('acc-cad-debit',  'DEBIT',  'CAD', 1250000, 12500.00),
  ('acc-cad-credit', 'CREDIT', 'CAD',       0,     0.00),
  ('acc-usd-debit',  'DEBIT',  'USD',  300000,  3000.00);

INSERT INTO float_account_balance_daily (account_id, snapshot_date, currency, balance_minor, balance)
SELECT 'acc-cad-debit', (now() AT TIME ZONE 'UTC')::date - g, 'CAD', (10000 + (60 - g) * 25) * 100, 10000 + (60 - g) * 25
FROM generate_series(1, 60) g;
INSERT INTO float_account_balance_daily (account_id, snapshot_date, currency, balance_minor, balance)
VALUES ('acc-usd-debit', (now() AT TIME ZONE 'UTC')::date - 5, 'USD', 300000, 3000.00);

-- Card payments: (id, days ago, amount, merchant, category, card, person, receipts, stage, merchant currency, merchant amount, link)
INSERT INTO float_card_transactions
  (id, type, transacted_at, created_at, amount, currency, merchant_amount, merchant_currency, merchant_name, merchant_raw_name,
   merchant_category_name, card_id, card_name, user_email, team_name, receipt_count, accounting_stage, review_status, raw)
SELECT v.id, 'CAPTURE', now() - (v.ago || ' days')::interval, now() - (v.ago || ' days')::interval, v.amount, v.currency,
       v.m_amount, v.m_currency, v.merchant, upper(v.merchant) || ' *0042', v.category, v.card_id, v.card, v.person, v.team,
       v.receipts, v.stage, 'NOT_STARTED', jsonb_build_object('float_url', v.link)
FROM (VALUES
  ('ct-01',   1, 120.00, 'CAD', 120.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 0, 'IN_REVIEW',       'https://app.floatfinancial.com/spend/ct-01'),
  ('ct-02',   3, 120.00, 'CAD', 120.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 1, 'READY_TO_EXPORT', 'https://app.floatfinancial.com/spend/ct-02'),
  ('ct-03',   5,  60.00, 'CAD',  60.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 0, 'IN_REVIEW',       NULL),
  ('ct-04',   8,  60.00, 'CAD',  60.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 0, 'IN_REVIEW',       'javascript:alert(1)'),
  ('ct-05',  12,  40.00, 'CAD',  40.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 2, 'EXPORTED',        NULL),
  ('ct-06',  15, 800.00, 'CAD', 580.00, 'USD', 'Juniper Air',     'Travel',   'card-2', 'Travel',            'blake@example.test', 'Sales',       0, 'IN_REVIEW',       NULL),
  ('ct-07',  20, 300.00, 'CAD', 300.00, 'CAD', 'Juniper Air',     'Travel',   'card-2', 'Travel',            'blake@example.test', 'Sales',       1, 'IN_REVIEW',       NULL),
  ('ct-08',  25, 100.00, 'CAD',  55.00, 'GBP', 'Juniper Air',     'Travel',   'card-2', 'Travel',            'blake@example.test', 'Sales',       0, 'IN_REVIEW',       NULL),
  ('ct-09',  40, 500.00, 'CAD', 500.00, 'CAD', 'Harbour Print',   'Office',   'card-2', 'Travel',            'blake@example.test', 'Sales',       0, 'EXPORTED',        NULL),
  ('ct-10',  50, 300.00, 'CAD', 300.00, 'CAD', 'Harbour Print',   'Office',   'card-2', 'Travel',            'blake@example.test', 'Sales',       1, 'EXPORTED',        NULL),
  ('ct-11', 200, 900.00, 'CAD', 900.00, 'CAD', 'Northwind Cloud', 'Software', 'card-1', 'Engineering tools', 'avery@example.test', 'Engineering', 1, 'EXPORTED',        NULL),
  ('ct-12', 400, 999.00, 'CAD', 999.00, 'CAD', 'Old Supplier 50%_off', NULL,  'card-1', 'Engineering tools', 'avery@example.test', NULL,          0, 'EXPORTED',        NULL),
  ('ct-13',   4,  75.00, 'USD',  75.00, 'USD', 'Quill Hosting',   'Software', 'card-3', 'US card',           'avery@example.test', 'Engineering', 0, 'IN_REVIEW',       NULL)
) AS v(id, ago, amount, currency, m_amount, m_currency, merchant, category, card_id, card, person, team, receipts, stage, link);

INSERT INTO float_card_transactions
  (id, type, transacted_at, created_at, amount, currency, merchant_amount, merchant_currency, merchant_name, merchant_category_name,
   card_id, card_name, user_email, receipt_count, accounting_stage)
VALUES ('ct-r1', 'REFUND', now() - interval '6 days', now() - interval '6 days', 50.00, 'CAD', 50.00, 'CAD', 'Juniper Air', 'Travel',
        'card-2', 'Travel', 'blake@example.test', 0, 'IN_REVIEW');

-- The ledger. Card payments and the refund are mirrored here, as in Float.
INSERT INTO float_account_transactions (id, type, description, created_at, amount, currency, account_id, account_type)
SELECT 'at-' || c.id, c.type, 'Card ' || lower(c.type), c.created_at,
       CASE WHEN c.type = 'REFUND' THEN c.amount ELSE -c.amount END, c.currency,
       CASE WHEN c.currency = 'CAD' THEN 'acc-cad-debit' ELSE 'acc-usd-debit' END, 'DEBIT'
FROM float_card_transactions c;

INSERT INTO float_account_transactions (id, type, description, created_at, amount, currency, account_id, account_type, vendor_name) VALUES
  ('at-top-1',  'TOPUP',              'Top-up from bank', now() - interval '10 days',  5000.00, 'CAD', 'acc-cad-debit', 'DEBIT', NULL),
  ('at-int-1',  'INTEREST',           NULL,               now() - interval '2 days',     12.50, 'CAD', 'acc-cad-debit', 'DEBIT', NULL),
  ('at-wd-1',   'FUND_WITHDRAWAL',    NULL,               now() - interval '18 days',  -400.00, 'CAD', 'acc-cad-debit', 'DEBIT', NULL),
  ('at-fx-out', 'FX_TRANSFER_DEBIT',  NULL,               now() - interval '9 days',  -1000.00, 'USD', 'acc-usd-debit', 'DEBIT', NULL),
  ('at-fx-in',  'FX_TRANSFER_CREDIT', NULL,               now() - interval '9 days',   1370.00, 'CAD', 'acc-cad-debit', 'DEBIT', NULL),
  ('at-top-2',  'TOPUP',              'Top-up from bank', now() - interval '30 days 1 hour', 2000.00, 'USD', 'acc-usd-debit', 'DEBIT', NULL),
  ('at-bill-1', 'BILL_PAY_WITHDRAWAL', NULL,              now() - interval '45 days',  -250.00, 'CAD', 'acc-cad-debit', 'DEBIT', 'Maple Legal LLP');
