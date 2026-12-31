{% macro match_key(name) %}{{ return(adapter.dispatch('match_key')(name)) }}{% endmacro %}

{% macro default__match_key(name) -%}
    regexp_replace(upper(strip_accents({{ name }})), '[^A-Z0-9]', '', 'g')
{%- endmacro %}

{% macro bigquery__match_key(name) -%}
    regexp_replace(normalize(upper({{ name }}), nfd), '[^A-Z0-9]', '')
{%- endmacro %}


{% macro week_start(day) %}{{ return(adapter.dispatch('week_start')(day)) }}{% endmacro %}

{% macro default__week_start(day) -%}
    cast(date_trunc('week', {{ day }}) as date)
{%- endmacro %}

{% macro bigquery__week_start(day) -%}
    date_trunc({{ day }}, isoweek)
{%- endmacro %}


{% macro month_start(day) %}{{ return(adapter.dispatch('month_start')(day)) }}{% endmacro %}

{% macro default__month_start(day) -%}
    cast(date_trunc('month', {{ day }}) as date)
{%- endmacro %}

{% macro bigquery__month_start(day) -%}
    date_trunc({{ day }}, month)
{%- endmacro %}


{% macro add_days(day, days) %}{{ return(adapter.dispatch('add_days')(day, days)) }}{% endmacro %}

{% macro default__add_days(day, days) -%}
    ({{ day }} + {{ days }})
{%- endmacro %}

{% macro bigquery__add_days(day, days) -%}
    date_add({{ day }}, interval {{ days }} day)
{%- endmacro %}


{% macro month_end(month) -%}
    last_day({{ month }})
{%- endmacro %}


{% macro money(value) %}{{ return(adapter.dispatch('money')(value)) }}{% endmacro %}

{% macro default__money(value) -%}
    cast(round(cast({{ value }} as decimal(18, 9)), 4) as decimal(9, 4))
{%- endmacro %}

{% macro bigquery__money(value) -%}
    round(cast({{ value }} as numeric), 4)
{%- endmacro %}
