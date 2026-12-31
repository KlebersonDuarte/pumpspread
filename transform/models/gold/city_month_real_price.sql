with valid_price as (
    select *, {{ month_start('collected_on') }} as month
    from {{ ref('fact_price') }}
    where quality_flag = 'ok'
),

statistics as (
    {{ price_statistics('valid_price', ['city_code', 'month', 'product_code']) }}
),

latest_inflation as (
    select month as base_month, index_number as base_index
    from {{ source('bronze', 'inflation_month') }}
    order by month desc
    limit 1
)

select
    statistics.city_code,
    statistics.month,
    statistics.product_code,
    statistics.observed as stations,
    statistics.median_price as nominal_price,
    {{ money('statistics.median_price * latest_inflation.base_index / inflation.index_number') }}
        as real_price,
    case when inflation.month is not null then latest_inflation.base_month end as base_month,
    exists (
        select 1
        from {{ ref('product_coverage') }} as coverage
        where
            coverage.product_code = statistics.product_code
            and coverage.covered_from <= statistics.month
            and coverage.covered_to >= {{ month_end('statistics.month') }}
    ) as is_complete
from statistics
left join {{ source('bronze', 'inflation_month') }} as inflation
    on statistics.month = inflation.month
left join latest_inflation on true
