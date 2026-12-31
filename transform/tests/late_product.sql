{{ config(severity='warn') }}

with last_weeks as (
    select product_code, max(week_start) as last_week
    from {{ ref('city_week_price') }}
    group by product_code
),

newest as (
    select max(last_week) as week_start from last_weeks
)

select last_weeks.product_code, last_weeks.last_week
from last_weeks
cross join newest
where
    last_weeks.last_week < newest.week_start
    and last_weeks.last_week >= {{ add_days('newest.week_start', -28) }}
