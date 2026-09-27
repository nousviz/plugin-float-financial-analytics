-- 001_float_core.sql — Float Financial Analytics schema (v0.1.0).
--
-- One table per Float dataset. Money columns keep Float's integer minor units
-- (`*_minor`, exact) plus a major-unit NUMERIC derived from the currency's
-- ISO 4217 exponent. Amounts are never summed across currencies: every
-- aggregate in the dashboards groups by `currency`.
--
-- `raw` keeps the full API record so fields added later need no resync.
-- `created_at` / `updated_at` are Float's timestamps; `synced_at` is ours.
-- Every CREATE here has a matching DROP in 001_float_core_down.sql (G-32).

-- ── Card spend ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS float_card_transactions (
    id                       TEXT PRIMARY KEY,
    type                     TEXT,              -- CAPTURE | REFUND
    transacted_at            TIMESTAMPTZ,
    authorized_at            TIMESTAMPTZ,
    created_at               TIMESTAMPTZ,
    updated_at               TIMESTAMPTZ,
    amount_minor             BIGINT,
    currency                 TEXT,
    amount                   NUMERIC(20, 4),
    merchant_amount_minor    BIGINT,
    merchant_currency        TEXT,
    merchant_amount          NUMERIC(20, 4),
    merchant_name            TEXT,
    merchant_raw_name        TEXT,
    merchant_category_code   TEXT,
    merchant_category_name   TEXT,
    card_id                  TEXT,
    card_name                TEXT,
    user_id                  TEXT,
    user_email               TEXT,
    team_id                  TEXT,
    team_name                TEXT,
    vendor_id                TEXT,
    review_status            TEXT,
    accounting_stage         TEXT,
    spend_compliance_status  TEXT,
    is_valid_for_export      BOOLEAN,
    receipt_count            INTEGER NOT NULL DEFAULT 0,
    raw                      JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_float_card_tx_transacted ON float_card_transactions (transacted_at);
CREATE INDEX IF NOT EXISTS idx_float_card_tx_currency ON float_card_transactions (currency);

-- ── Account ledger ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS float_account_transactions (
    id                   TEXT PRIMARY KEY,
    type                 TEXT,
    description          TEXT,
    created_at           TIMESTAMPTZ,
    updated_at           TIMESTAMPTZ,
    amount_minor         BIGINT,
    currency             TEXT,
    amount               NUMERIC(20, 4),
    account_id           TEXT,
    account_type         TEXT,
    spender_email        TEXT,
    team_name            TEXT,
    vendor_name          TEXT,
    gl_code_external_id  TEXT,
    raw                  JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_float_acct_tx_created ON float_account_transactions (created_at);

-- ── Bills + payments ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS float_bills (
    id                    TEXT PRIMARY KEY,
    status                TEXT,
    export_status         TEXT,
    invoice_number        TEXT,
    invoice_date          DATE,
    due_date              DATE,
    payment_terms         TEXT,
    memo                  TEXT,
    payee_id              TEXT,
    payee_name            TEXT,
    creator_email         TEXT,
    approval_policy_name  TEXT,
    funding_source_name   TEXT,
    amount_minor          BIGINT,
    currency              TEXT,
    amount                NUMERIC(20, 4),
    created_at            TIMESTAMPTZ,
    updated_at            TIMESTAMPTZ,
    raw                   JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_float_bills_due ON float_bills (due_date);

CREATE TABLE IF NOT EXISTS float_payments (
    id                      TEXT PRIMARY KEY,
    payment_date            DATE,
    status                  TEXT,
    resource_id             TEXT,
    resource_type           TEXT,             -- BILL | EXPENSE_REPORT | DIRECT_PAYMENT
    amount_minor            BIGINT,
    currency                TEXT,
    amount                  NUMERIC(20, 4),
    failure_reason          TEXT,
    funding_source_name     TEXT,
    account_transaction_id  TEXT,
    raw                     JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_float_payments_date ON float_payments (payment_date);

-- ── Reimbursements ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS float_reimbursements (
    id                        TEXT PRIMARY KEY,
    title                     TEXT,
    requester_email           TEXT,
    team_name                 TEXT,
    approval_state            TEXT,
    payment_status            TEXT,
    marked_as_paid            BOOLEAN,
    export_status             TEXT,
    accounting_review_status  TEXT,
    amount_minor              BIGINT,
    currency                  TEXT,
    amount                    NUMERIC(20, 4),
    expense_count             INTEGER NOT NULL DEFAULT 0,
    approved_at               TIMESTAMPTZ,
    created_at                TIMESTAMPTZ,
    updated_at                TIMESTAMPTZ,
    raw                       JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at                 TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_float_reimb_created ON float_reimbursements (created_at);

-- ── Reference data (fully refreshed each sync) ──────────────────────────────
CREATE TABLE IF NOT EXISTS float_accounts (
    id             TEXT PRIMARY KEY,
    type           TEXT,                      -- CREDIT | DEBIT
    currency       TEXT,
    balance_minor  BIGINT,
    balance        NUMERIC(20, 4),
    raw            JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One balance per account per UTC day (last sync of the day wins). Float has
-- no balance-history endpoint, so this history starts at install.
CREATE TABLE IF NOT EXISTS float_account_balance_daily (
    account_id     TEXT NOT NULL,
    snapshot_date  DATE NOT NULL,
    currency       TEXT,
    balance_minor  BIGINT,
    balance        NUMERIC(20, 4),
    synced_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, snapshot_date)
);

CREATE TABLE IF NOT EXISTS float_cards (
    id                    TEXT PRIMARY KEY,
    name                  TEXT,
    user_id               TEXT,
    user_email            TEXT,
    card_type             TEXT,               -- PHYSICAL | VIRTUAL
    card_network          TEXT,
    paused_state          TEXT,
    activation_state      TEXT,
    currency              TEXT,
    last_four_digits      TEXT,
    limit_minor           BIGINT,
    limit_amount          NUMERIC(20, 4),
    spending_power_minor  BIGINT,
    spending_power        NUMERIC(20, 4),
    reload_interval       TEXT,
    created_at            TIMESTAMPTZ,
    raw                   JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS float_users (
    id          TEXT PRIMARY KEY,
    email       TEXT,
    first_name  TEXT,
    last_name   TEXT,
    role        TEXT,
    team_ids    TEXT[] NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ,
    raw         JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS float_teams (
    id             TEXT PRIMARY KEY,
    name           TEXT,
    member_count   INTEGER NOT NULL DEFAULT 0,
    manager_count  INTEGER NOT NULL DEFAULT 0,
    raw            JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS float_vendors (
    id           TEXT PRIMARY KEY,
    name         TEXT,
    currency     TEXT,
    external_id  TEXT,
    raw          JSONB NOT NULL DEFAULT '{}'::jsonb,
    synced_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── Sync state ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS float_sync_state (
    key         TEXT PRIMARY KEY,
    value       JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
