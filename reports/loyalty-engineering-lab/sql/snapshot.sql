CREATE TABLE IF NOT EXISTS raw_accounts (
    account_id TEXT PRIMARY KEY CHECK (account_id <> '')
) STRICT;

CREATE TABLE IF NOT EXISTS raw_purchases (
    purchase_id TEXT PRIMARY KEY CHECK (purchase_id <> ''),
    account_id TEXT NOT NULL REFERENCES raw_accounts (account_id)
) STRICT;

CREATE TABLE IF NOT EXISTS raw_accruals (
    delivery_number INTEGER PRIMARY KEY,
    purchase_id TEXT NOT NULL REFERENCES raw_purchases (purchase_id),
    event_id TEXT NOT NULL CHECK (event_id <> ''),
    revision INTEGER NOT NULL CHECK (revision > 0),
    points INTEGER NOT NULL CHECK (points >= 0)
) STRICT;

CREATE VIEW IF NOT EXISTS accrual_revisions AS
SELECT DISTINCT purchase_id, event_id, revision, points
FROM raw_accruals;

CREATE TABLE IF NOT EXISTS raw_batches (
    delivery_number INTEGER PRIMARY KEY,
    accounts_csv BLOB NOT NULL,
    purchases_csv BLOB NOT NULL,
    accruals_csv BLOB NOT NULL
) STRICT;
