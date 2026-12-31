select *
from {{ ref('city_week_price') }}
where
    not (lowest_price > 0 and lowest_price <= median_price and median_price <= highest_price)
    or stations < 1
    or spread < 0
    or (spread is null) = enough_stations
