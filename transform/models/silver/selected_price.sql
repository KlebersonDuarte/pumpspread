{{ config(materialized='view') }}

with ranked_files as (
    select
        days.product,
        days.collected_on,
        days.source_sha256,
        row_number() over (
            partition by days.product, days.collected_on
            order by
                case files.tier when 'half_year' then 1 when 'month' then 2 else 3 end,
                files.last_day desc,
                files.downloaded_at desc,
                files.sha256
        ) as preference
    from (
        select distinct product, collected_on, source_sha256
        from {{ source('bronze', 'price') }}
    ) as days
    inner join {{ source('bronze', 'source_file') }} as files on days.source_sha256 = files.sha256
)

select
    prices.station_key,
    products.product_code,
    prices.collected_on,
    prices.price,
    prices.state,
    prices.city_name,
    cities.city_code
from {{ source('bronze', 'price') }} as prices
inner join ranked_files
    on prices.product = ranked_files.product
    and prices.collected_on = ranked_files.collected_on
    and prices.source_sha256 = ranked_files.source_sha256
    and ranked_files.preference = 1
left join {{ ref('dim_product') }} as products on prices.product = products.survey_name
left join {{ ref('city_name_match') }} as cities
    on prices.state = cities.state
    and {{ match_key('prices.city_name') }} = cities.match_key
