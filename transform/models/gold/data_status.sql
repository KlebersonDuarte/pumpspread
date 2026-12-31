select
    prices.*,
    weeks.last_complete_week,
    inflation.last_inflation_month,
    files.last_download
from (
    select
        min(collected_on) as first_survey_day,
        max(collected_on) as last_survey_day,
        count(*) as prices,
        count(distinct city_code) as cities,
        count(distinct station_key) as stations,
        sum(case when quality_flag = 'conflict' then 1 else 0 end) as conflicts,
        sum(case when quality_flag = 'out_of_limits' then 1 else 0 end) as out_of_limits,
        sum(case when quality_flag = 'far_from_median' then 1 else 0 end) as far_from_median
    from {{ ref('fact_price') }}
) as prices
cross join (
    select max(week_start) as last_complete_week from {{ ref('city_week_price') }}
) as weeks
cross join (
    select max(month) as last_inflation_month from {{ source('bronze', 'inflation_month') }}
) as inflation
cross join (
    select max(downloaded_at) as last_download from {{ source('bronze', 'source_file') }}
) as files
