with valid_price as (
    select *, {{ month_start('collected_on') }} as month
    from {{ ref('fact_price') }}
    where quality_flag = 'ok'
),

statistics as (
    {{ price_statistics('valid_price', ['city_code', 'month', 'product_code']) }}
),

calculated as (
    select
        statistics.city_code,
        statistics.month,
        statistics.product_code,
        statistics.observed as stations,
        statistics.median_price as nominal_price,
        exists (
            select 1
            from {{ ref('product_coverage') }} as coverage
            where
                coverage.product_code = statistics.product_code
                and coverage.covered_from <= statistics.month
                and coverage.covered_to >= {{ month_end('statistics.month') }}
        ) as is_complete
    from statistics
),

{% if has_history() %}
published as (
    select city_code, month, product_code, stations, nominal_price
    from {{ source('published', 'city_month_real_price') }}
),

months as (
    select *
    from calculated
    where
        is_complete
        or not exists (
            select 1
            from published
            where
                published.product_code = calculated.product_code
                and published.month = calculated.month
        )
    union all
    select published.*, true as is_complete
    from published
    where not exists (
        select 1
        from calculated
        where
            calculated.product_code = published.product_code
            and calculated.month = published.month
            and calculated.is_complete
    )
),
{% else %}
months as (
    select * from calculated
),
{% endif %}

latest_inflation as (
    select month as base_month, index_number as base_index
    from {{ source('bronze', 'inflation_month') }}
    order by month desc
    limit 1
)

select
    months.city_code,
    months.month,
    months.product_code,
    months.stations,
    months.nominal_price,
    {{ money('months.nominal_price * latest_inflation.base_index / inflation.index_number') }}
        as real_price,
    case when inflation.month is not null then latest_inflation.base_month end as base_month,
    months.is_complete
from months
left join {{ source('bronze', 'inflation_month') }} as inflation
    on months.month = inflation.month
left join latest_inflation on true
