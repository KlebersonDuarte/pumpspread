{% macro match_key(name) -%}
    regexp_replace(upper(strip_accents({{ name }})), '[^A-Z0-9]', '', 'g')
{%- endmacro %}

{% macro week_start(day) -%}
    cast(date_trunc('week', {{ day }}) as date)
{%- endmacro %}

{% macro month_start(day) -%}
    cast(date_trunc('month', {{ day }}) as date)
{%- endmacro %}

{% macro month_end(month) -%}
    last_day({{ month }})
{%- endmacro %}

{% macro add_days(day, days) -%}
    ({{ day }} + {{ days }})
{%- endmacro %}

{% macro money(value) -%}
    cast(round({{ value }}, 4) as decimal(9, 4))
{%- endmacro %}
