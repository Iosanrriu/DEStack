SELECT
    t.partner_code,
    l.category_code,
    count(DISTINCT p.purchase_id) AS purchase_count,
    sum(l.amount_cents) AS gross_amount_cents
FROM raw_purchases AS p
JOIN synthetic_transactions AS t ON t.purchase_id = p.purchase_id
JOIN synthetic_transaction_lines AS l ON l.purchase_id = p.purchase_id
GROUP BY t.partner_code, l.category_code
ORDER BY t.partner_code, l.category_code;
