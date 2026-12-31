with weeks as (
    select distinct product_code, week_start from {{ ref('fact_price') }}
),

working_days as (
    select 0 as day_number
    union all select 1
    union all select 2
    union all select 3
    union all select 4
)

select weeks.product_code, weeks.week_start
from weeks
cross join working_days
where exists (
    select 1
    from {{ ref('product_coverage') }} as coverage
    where
        coverage.product_code = weeks.product_code
        and {{ add_days('weeks.week_start', 'working_days.day_number') }}
        between coverage.covered_from and coverage.covered_to
)
group by weeks.product_code, weeks.week_start
having count(*) = 5
