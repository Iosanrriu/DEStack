select purchase_id, account_id
from {{ ref('fixture_purchases') }}
