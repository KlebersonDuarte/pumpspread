{% macro price_statistics(relation, keys, price='price', counted='station_key') %}
    select
        {{ keys | join(', ') }},
        count(distinct counted) as observed,
        min(value) as lowest_price,
        {{ money('avg(case when 2 * place between size and size + 2 then value end)') }}
            as median_price,
        max(value) as highest_price
    from (
        select
            {{ keys | join(', ') }},
            {{ counted }} as counted,
            {{ price }} as value,
            row_number() over (partition by {{ keys | join(', ') }} order by {{ price }}) as place,
            count(*) over (partition by {{ keys | join(', ') }}) as size
        from {{ relation }}
    ) as ranked
    group by {{ keys | join(', ') }}
{% endmacro %}
