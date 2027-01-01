with accounts as (
    select distinct account_id
    from {{ ref('bronze_accounts') }}
), account_events as (
    select purchases.account_id,
           count(*) as current_event_count,
           sum(accruals.points) as accrued_points
    from {{ ref('silver_accruals') }} as accruals
    join {{ ref('silver_purchases') }} as purchases
        on purchases.purchase_id = accruals.purchase_id
    group by purchases.account_id
)
select accounts.account_id,
       coalesce(account_events.current_event_count, 0) as current_event_count,
       coalesce(account_events.accrued_points, 0) as accrued_points
from accounts
left join account_events on account_events.account_id = accounts.account_id
