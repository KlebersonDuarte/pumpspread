{{ config(cluster_by=['city_code', 'product_code'] if target.type == 'bigquery' else none) }}

with daily as (
    select
        station_key,
        product_code,
        collected_on,
        {{ week_start('collected_on') }} as week_start,
        min(city_code) as city_code,
        case
            when min(price) = max(price) and min(city_code) = max(city_code) then min(price)
        end as price
    from {{ ref('selected_price') }}
    group by station_key, product_code, collected_on
),

checked as (
    select
        daily.*,
        coalesce(
            daily.price between products.min_valid_price and products.max_valid_price, false
        ) as within_limits
    from daily
    inner join {{ ref('dim_product') }} as products on daily.product_code = products.product_code
),

within_limits as (
    select * from checked where within_limits
),

usual as (
    {{ price_statistics('within_limits', ['city_code', 'week_start', 'product_code']) }}
)

select
    checked.station_key,
    checked.product_code,
    checked.collected_on,
    checked.city_code,
    checked.week_start,
    checked.price,
    case
        when checked.price is null then 'conflict'
        when not checked.within_limits then 'out_of_limits'
        when
            usual.observed >= {{ var('min_stations') }}
            and (
                checked.price < usual.median_price * {{ var('lowest_share_of_median') }}
                or checked.price > usual.median_price * {{ var('highest_share_of_median') }}
            )
            then 'far_from_median'
        else 'ok'
    end as quality_flag
from checked
left join usual
    on checked.city_code = usual.city_code
    and checked.week_start = usual.week_start
    and checked.product_code = usual.product_code
