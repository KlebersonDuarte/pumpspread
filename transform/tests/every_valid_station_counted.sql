with expected as (
    select facts.product_code, facts.week_start, count(distinct facts.station_key) as stations
    from {{ ref('fact_price') }} as facts
    inner join {{ ref('complete_week') }} as weeks
        on facts.product_code = weeks.product_code
        and facts.week_start = weeks.week_start
    where facts.quality_flag = 'ok'
    group by facts.product_code, facts.week_start
),

published as (
    select product_code, week_start, sum(stations) as stations
    from {{ ref('city_week_price') }}
    group by product_code, week_start
)

select expected.product_code, expected.week_start
from expected
left join published
    on expected.product_code = published.product_code
    and expected.week_start = published.week_start
where published.stations is distinct from expected.stations
