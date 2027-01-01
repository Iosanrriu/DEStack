select distinct purchase_id, account_id
from {{ ref('bronze_purchases') }}
