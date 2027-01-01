{% macro multiset_difference(actual, expected) %}
(select * from {{ actual }} except all select * from {{ expected }})
union all
(select * from {{ expected }} except all select * from {{ actual }})
{% endmacro %}
