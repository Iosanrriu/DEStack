WITH line_totals AS (
    SELECT
        purchase_id,
        sum(amount_cents) AS line_amount_cents,
        sum(is_eligible * amount_cents) AS eligible_amount_cents
    FROM synthetic_transaction_lines
    GROUP BY purchase_id
),
ranked_revisions AS (
    SELECT
        purchase_id,
        points,
        row_number() OVER (
            PARTITION BY purchase_id, event_id ORDER BY revision DESC
        ) AS revision_rank
    FROM accrual_revisions
),
point_totals AS (
    SELECT purchase_id, sum(points) AS accrued_points
    FROM ranked_revisions
    WHERE revision_rank = 1
    GROUP BY purchase_id
),
purchase_keys AS (
    SELECT purchase_id FROM raw_purchases
    UNION
    SELECT purchase_id FROM synthetic_transactions
    UNION
    SELECT purchase_id FROM line_totals
    UNION
    SELECT purchase_id FROM point_totals
),
comparison AS (
    SELECT
        k.purchase_id,
        p.account_id,
        t.recorded_amount_cents,
        l.line_amount_cents,
        l.eligible_amount_cents,
        l.eligible_amount_cents / 100 AS expected_points,
        coalesce(r.accrued_points, 0) AS accrued_points,
        p.purchase_id IS NULL AS missing_purchase,
        p.purchase_id IS NOT NULL AND a.account_id IS NULL AS missing_account,
        t.purchase_id IS NULL AS missing_transaction,
        l.purchase_id IS NULL AS missing_lines
    FROM purchase_keys AS k
    LEFT JOIN raw_purchases AS p ON p.purchase_id = k.purchase_id
    LEFT JOIN raw_accounts AS a ON a.account_id = p.account_id
    LEFT JOIN synthetic_transactions AS t ON t.purchase_id = k.purchase_id
    LEFT JOIN line_totals AS l ON l.purchase_id = k.purchase_id
    LEFT JOIN point_totals AS r ON r.purchase_id = k.purchase_id
)
SELECT
    purchase_id,
    account_id,
    recorded_amount_cents,
    line_amount_cents,
    eligible_amount_cents,
    expected_points,
    accrued_points,
    missing_purchase,
    missing_account,
    missing_transaction,
    missing_lines,
    recorded_amount_cents <> line_amount_cents AS amount_mismatch,
    expected_points <> accrued_points AS points_mismatch
FROM comparison
ORDER BY purchase_id;
