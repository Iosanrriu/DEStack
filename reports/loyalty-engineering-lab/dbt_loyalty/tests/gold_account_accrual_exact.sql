with expected(account_id, current_event_count, accrued_points) as (
    values ('A-101', 3, 200), ('A-202', 1, 40), ('A-303', 0, 0)
)
{{ multiset_difference(ref('gold_account_accrual'), 'expected') }}
