-- Synthetic SQLite contract v2 (BN-221-01); bind :program_id and :cycle_id.
WITH
manifest AS (
    SELECT role, delivery_id FROM accepted_inputs
    WHERE program_id = :program_id AND cycle_id = :cycle_id
),
manifest_gate AS (
    SELECT CASE WHEN COUNT(*) = 3 AND COUNT(delivery_id) = 3
                     AND SUM(CASE WHEN role = 'previous' THEN 1 ELSE 0 END) = 1
                     AND SUM(CASE WHEN role = 'movements' THEN 1 ELSE 0 END) = 1
                     AND SUM(CASE WHEN role = 'final' THEN 1 ELSE 0 END) = 1
                THEN 0 ELSE 1 END AS bad_manifest
    FROM manifest
),
selected_manifest AS (
    SELECT role, delivery_id FROM manifest CROSS JOIN manifest_gate
    WHERE bad_manifest = 0
),
population AS (
    SELECT person_id, COUNT(*) AS n FROM expected_population
    WHERE program_id = :program_id AND cycle_id = :cycle_id
    GROUP BY person_id
),
previous_rows AS (
    SELECT b.person_id, b.amount FROM previous_balance b
    JOIN selected_manifest m ON m.role = 'previous' AND m.delivery_id = b.delivery_id
    WHERE b.program_id = :program_id AND b.cycle_id = :cycle_id
),
final_rows AS (
    SELECT b.person_id, b.amount FROM final_balance b
    JOIN selected_manifest m ON m.role = 'final' AND m.delivery_id = b.delivery_id
    WHERE b.program_id = :program_id AND b.cycle_id = :cycle_id
),
event_rows AS (
    SELECT e.person_id, e.event_id, e.amount FROM movements e
    JOIN selected_manifest m ON m.role = 'movements' AND m.delivery_id = e.delivery_id
    WHERE e.program_id = :program_id AND e.cycle_id = :cycle_id
),
event_counts AS (
    SELECT event_id, COUNT(*) AS n FROM event_rows
    WHERE event_id IS NOT NULL GROUP BY event_id
),
previous_by_person AS (
    SELECT person_id, COUNT(*) AS n, COUNT(*) - COUNT(amount) AS invalid,
           CASE WHEN COUNT(*) = 1 THEN MIN(amount) END AS amount
    FROM previous_rows GROUP BY person_id
),
final_by_person AS (
    SELECT person_id, COUNT(*) AS n, COUNT(*) - COUNT(amount) AS invalid,
           CASE WHEN COUNT(*) = 1 THEN MIN(amount) END AS amount
    FROM final_rows GROUP BY person_id
),
movement_stats AS (
    SELECT e.person_id, SUM(e.amount) AS total,
           MAX(CASE WHEN c.n > 1 THEN 1 ELSE 0 END) AS repeated,
           MAX(CASE WHEN e.event_id IS NULL OR e.amount IS NULL THEN 1 ELSE 0 END) AS invalid
    FROM event_rows e LEFT JOIN event_counts c ON c.event_id = e.event_id
    GROUP BY e.person_id
),
person_keys AS (
    SELECT person_id FROM population
    UNION SELECT person_id FROM previous_by_person
    UNION SELECT person_id FROM movement_stats
    UNION SELECT person_id FROM final_by_person
),
diagnostics AS (
    SELECT k.person_id, p.amount AS previous_amount,
           CASE WHEN m.repeated = 0 AND m.invalid = 0 THEN m.total END AS movement_amount,
           f.amount AS final_amount,
           CASE WHEN pop.n > 1 OR p.n > 1 OR f.n > 1 OR m.repeated = 1 THEN 1 ELSE 0 END AS duplicate_key,
           CASE WHEN p.invalid > 0 OR f.invalid > 0 OR m.invalid = 1 THEN 1 ELSE 0 END AS invalid_input,
           CASE WHEN p.n IS NULL OR m.person_id IS NULL OR f.n IS NULL THEN 1 ELSE 0 END AS missing_input,
           CASE WHEN pop.n IS NULL THEN 1 ELSE 0 END AS unexpected_person
    FROM person_keys k
    LEFT JOIN population pop ON pop.person_id = k.person_id
    LEFT JOIN previous_by_person p ON p.person_id = k.person_id
    LEFT JOIN movement_stats m ON m.person_id = k.person_id
    LEFT JOIN final_by_person f ON f.person_id = k.person_id
    WHERE k.person_id IS NOT NULL
)
SELECT :program_id AS program_id, :cycle_id AS cycle_id, NULL AS person_id,
       NULL AS previous_amount, NULL AS movement_amount, NULL AS final_amount, NULL AS difference,
       bad_manifest,
       CASE WHEN EXISTS (SELECT 1 FROM person_keys WHERE person_id IS NULL)
            THEN 1 ELSE 0 END AS invalid_key,
       0 AS duplicate_key, 0 AS invalid_input, 0 AS missing_input, 0 AS unexpected_person
FROM manifest_gate
UNION ALL
SELECT :program_id AS program_id, :cycle_id AS cycle_id, person_id, previous_amount, movement_amount,
       final_amount, previous_amount + movement_amount - final_amount, 0, 0,
       duplicate_key, invalid_input, missing_input, unexpected_person
FROM diagnostics CROSS JOIN manifest_gate
WHERE bad_manifest = 0;
