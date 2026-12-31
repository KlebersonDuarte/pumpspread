{{ config(severity='warn') }}

select *
from ({{ week_drops() }}) as drops
where
    not is_newest
    and week_start >= (
        select {{ add_days('max(week_start)', -182) }}
        from {{ ref('city_week_price') }}
    )
