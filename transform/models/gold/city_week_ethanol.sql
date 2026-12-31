select
    ethanol.city_code,
    ethanol.week_start,
    ethanol.median_price as ethanol_price,
    gasoline.median_price as gasoline_price,
    {{ money('ethanol.median_price / gasoline.median_price') }} as ethanol_ratio,
    ethanol.enough_stations and gasoline.enough_stations as enough_stations
from {{ ref('city_week_price') }} as ethanol
inner join {{ ref('city_week_price') }} as gasoline
    on ethanol.city_code = gasoline.city_code
    and ethanol.week_start = gasoline.week_start
where ethanol.product_code = 'ethanol' and gasoline.product_code = 'gasoline'
