{{ config(severity='warn') }}

{% set today = env_var('PUMPSPREAD_TODAY', run_started_at.strftime('%Y-%m-%d')) %}

select last_survey_day
from {{ ref('data_status') }}
where last_survey_day < {{ add_days("date '" ~ today ~ "'", -14) }}
