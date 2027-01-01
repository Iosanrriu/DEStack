select account_id
from {{ ref('fixture_accounts') }}
