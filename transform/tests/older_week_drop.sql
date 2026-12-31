{{ config(severity='warn') }}

select * from ({{ week_drops() }}) as drops where not is_newest
