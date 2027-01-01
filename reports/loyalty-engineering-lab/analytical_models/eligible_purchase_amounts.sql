SELECT
    p.purchase_id,
    sum(l.amount_cents) AS line_amount_cents,
    sum(l.is_eligible * l.amount_cents) AS eligible_amount_cents
FROM raw_purchases AS p
LEFT JOIN synthetic_transaction_lines AS l ON l.purchase_id = p.purchase_id
GROUP BY p.purchase_id
ORDER BY p.purchase_id;
