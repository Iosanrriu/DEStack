select purchase_id, event_id, revision, points
from {{ ref('fixture_accruals') }}
