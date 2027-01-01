WITH ranked_revisions AS (
    SELECT
        purchase_id,
        points,
        row_number() OVER (
            PARTITION BY purchase_id, event_id ORDER BY revision DESC
        ) AS revision_rank
    FROM accrual_revisions
)
SELECT
    a.account_id,
    count(r.purchase_id) AS current_event_count,
    coalesce(sum(r.points), 0) AS accrued_points
FROM raw_accounts AS a
LEFT JOIN raw_purchases AS p ON p.account_id = a.account_id
LEFT JOIN ranked_revisions AS r
    ON r.purchase_id = p.purchase_id AND r.revision_rank = 1
GROUP BY a.account_id
ORDER BY a.account_id;
