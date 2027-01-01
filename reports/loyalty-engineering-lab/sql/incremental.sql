CREATE TRIGGER IF NOT EXISTS stable_purchase_owner
BEFORE UPDATE OF account_id ON raw_purchases
WHEN old.account_id <> new.account_id
BEGIN
    SELECT RAISE(ABORT, 'Purchase ownership cannot change');
END;
