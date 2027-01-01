with expected(purchase_id, event_id, revision, points) as (
    values ('P-501', 'E-1', 2, 70), ('P-501', 'E-2', 1, 65),
           ('P-502', 'E-1', 1, 65), ('P-503', 'E-1', 1, 40)
)
{{ multiset_difference(ref('silver_accruals'), 'expected') }}
