{% macro week_drops() %}
    with volumes as (
        select product_code, week_start, sum(stations) as stations
        from {{ ref('city_week_price') }}
        group by product_code, week_start
    ),

    compared as (
        select
            week.product_code,
            week.week_start,
            week.stations,
            avg(earlier.stations) as usual_stations
        from volumes as week
        inner join volumes as earlier
            on week.product_code = earlier.product_code
            and earlier.week_start < week.week_start
            and earlier.week_start >= {{ add_days('week.week_start', -28) }}
        group by week.product_code, week.week_start, week.stations
        having count(*) = 4
    )

    select
        compared.*,
        compared.week_start = (select max(week_start) from volumes) as is_newest
    from compared
    where
        compared.stations < compared.usual_stations * (1 - {{ var('max_week_drop') }})
        and not exists (
            select 1
            from {{ ref('accepted_weeks') }} as accepted
            where
                accepted.product_code = compared.product_code
                and accepted.week_start = compared.week_start
        )
{% endmacro %}
