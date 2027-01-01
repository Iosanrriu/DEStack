with accounts as (
    select account_id from {{ ref('bronze_accounts') }}
), purchases as (
    select purchase_id, account_id from {{ ref('bronze_purchases') }}
), accruals as (
    select purchase_id, event_id, revision, points from {{ ref('bronze_accruals') }}
)
select 'invalid_account' as violation, account_id as record_key
from accounts
where account_id is null or account_id = ''

union all
select 'invalid_purchase', purchase_id
from purchases as p
where p.purchase_id is null or p.purchase_id = ''
    or not exists (select 1 from accounts as a where a.account_id = p.account_id)

union all
select 'invalid_accrual', purchase_id
from accruals as r
where r.event_id is null or r.event_id = ''
    or r.revision is null or r.revision <= 0
    or r.points is null or r.points < 0
    or not exists (select 1 from purchases as p where p.purchase_id = r.purchase_id)

union all
select 'conflicting_purchase_owner', purchase_id
from purchases
group by purchase_id
having count(distinct account_id) > 1

union all
select 'conflicting_accrual_revision', purchase_id
from accruals
group by purchase_id, event_id, revision
having count(distinct points) > 1
