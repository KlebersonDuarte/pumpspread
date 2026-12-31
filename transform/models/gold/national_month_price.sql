with complete as (
    select city_code, month, product_code, nominal_price
    from {{ ref('city_month_real_price') }}
    where is_complete
),

product_months as (
    select product_code, count(distinct month) as months
    from complete
    group by product_code
),

fixed_group as (
    select complete.product_code, complete.city_code
    from complete
    inner join product_months on complete.product_code = product_months.product_code
    group by complete.product_code, complete.city_code, product_months.months
    having count(*) >= product_months.months * cast({{ var('fixed_group_min_share') }} as numeric)
),

grouped as (
    select complete.*
    from complete
    inner join fixed_group
        on complete.product_code = fixed_group.product_code
        and complete.city_code = fixed_group.city_code
),

statistics as (
    {{ price_statistics('grouped', ['month', 'product_code'], 'nominal_price', 'city_code') }}
),

latest_inflation as (
    select month as base_month, index_number as base_index
    from {{ source('bronze', 'inflation_month') }}
    order by month desc
    limit 1
)

select
    statistics.month,
    statistics.product_code,
    statistics.observed as cities,
    statistics.median_price as nominal_price,
    {{ money('statistics.median_price * latest_inflation.base_index / inflation.index_number') }}
        as real_price,
    case when inflation.month is not null then latest_inflation.base_month end as base_month
from statistics
left join {{ source('bronze', 'inflation_month') }} as inflation
    on statistics.month = inflation.month
left join latest_inflation on true
