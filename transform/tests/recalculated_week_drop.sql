{{ config(enabled=has_history()) }}

with published as (
    select product_code, week_start, sum(stations) as stations
    from {{ source('published', 'city_week_price') }}
    group by product_code, week_start
),

current_weeks as (
    select product_code, week_start, sum(stations) as stations
    from {{ ref('city_week_price') }}
    group by product_code, week_start
)

select
    published.product_code,
    published.week_start,
    current_weeks.stations,
    published.stations as published_stations
from published
left join current_weeks
    on published.product_code = current_weeks.product_code
    and published.week_start = current_weeks.week_start
where
    coalesce(current_weeks.stations, 0) < published.stations * (1 - {{ var('max_week_drop') }})
    and not exists (
        select 1
        from {{ ref('accepted_weeks') }} as accepted
        where
            accepted.product_code = published.product_code
            and accepted.week_start = published.week_start
    )
