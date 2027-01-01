select purchase_id, event_id
from {{ ref('silver_accruals') }}
group by purchase_id, event_id
having count(*) > 1 or purchase_id is null or event_id is null
