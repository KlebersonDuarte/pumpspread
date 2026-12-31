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
)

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
