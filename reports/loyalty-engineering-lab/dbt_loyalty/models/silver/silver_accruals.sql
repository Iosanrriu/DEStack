with versions as (
    select distinct purchase_id, event_id, revision, points
    from {{ ref('bronze_accruals') }}
), ranked as (
    select purchase_id, event_id, revision, points,
           dense_rank() over (
               partition by purchase_id, event_id order by revision desc nulls last
           ) as revision_rank
    from versions
)
-- Keep ties visible for the contract tests rather than picking a payload.
select purchase_id, event_id, revision, points
from ranked
where revision_rank = 1
