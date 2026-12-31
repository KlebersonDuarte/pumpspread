with latest as (
    select
        facts.*,
        row_number() over (
            partition by facts.station_key, facts.product_code, facts.week_start
            order by facts.collected_on desc
        ) as recency
    from {{ ref('fact_price') }} as facts
    inner join {{ ref('complete_week') }} as weeks
        on facts.product_code = weeks.product_code
        and facts.week_start = weeks.week_start
    where facts.quality_flag = 'ok'
),

station_week as (
    select * from latest where recency = 1
),

statistics as (
    {{ price_statistics('station_week', ['city_code', 'week_start', 'product_code']) }}
),

calculated as (
    select
        city_code,
        week_start,
        product_code,
        observed as stations,
        lowest_price,
        median_price,
        highest_price,
        observed >= {{ var('min_stations') }} as enough_stations,
        case
            when observed >= {{ var('min_stations') }} then median_price - lowest_price
        end as spread
    from statistics
)

select * from calculated
{% if has_history() %}
union all by name
select *
from {{ source('published', 'city_week_price') }} as published
where not exists (
    select 1
    from calculated
    where
        calculated.product_code = published.product_code
        and calculated.week_start = published.week_start
)
{% endif %}
