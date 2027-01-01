-- Analytics-only enrichment for the purchase IDs in fixtures/purchases.csv.
CREATE TABLE synthetic_transactions (
    purchase_id TEXT PRIMARY KEY,
    partner_code TEXT NOT NULL CHECK (partner_code <> ''),
    recorded_amount_cents INTEGER NOT NULL CHECK (recorded_amount_cents >= 0)
) STRICT;

CREATE TABLE synthetic_transaction_lines (
    purchase_id TEXT NOT NULL,
    line_number INTEGER NOT NULL CHECK (line_number > 0),
    category_code TEXT NOT NULL CHECK (category_code <> ''),
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    is_eligible INTEGER NOT NULL CHECK (is_eligible IN (0, 1)),
    PRIMARY KEY (purchase_id, line_number)
) STRICT;

INSERT INTO synthetic_transactions VALUES
    ('P-501', 'CAFE', 7500),
    ('P-502', 'CAFE', 6500),
    ('P-503', 'SHOP', 4050);

INSERT INTO synthetic_transaction_lines VALUES
    ('P-501', 1, 'FOOD', 3500, 1),
    ('P-501', 2, 'FOOD', 3500, 1),
    ('P-501', 3, 'EXTRAS', 500, 0),
    ('P-502', 1, 'FOOD', 6500, 1),
    ('P-503', 1, 'GOODS', 1999, 1),
    ('P-503', 2, 'GOODS', 2051, 1);
