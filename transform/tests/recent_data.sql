{{ config(severity='warn') }}

select last_survey_day
from {{ ref('data_status') }}
where last_survey_day < {{ add_days('current_date', -14) }}
