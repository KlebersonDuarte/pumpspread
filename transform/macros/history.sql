{% macro has_history() %}
    {{- return(target.type == 'duckdb') -}}
{% endmacro %}
