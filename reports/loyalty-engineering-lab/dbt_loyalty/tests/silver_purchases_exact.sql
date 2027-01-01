with expected(purchase_id, account_id) as (
    values ('P-501', 'A-101'), ('P-502', 'A-101'), ('P-503', 'A-202'),
           ('P-504', 'A-303')
)
{{ multiset_difference(ref('silver_purchases'), 'expected') }}
