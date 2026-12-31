select state, {{ match_key('name') }} as match_key, city_code
from {{ ref('dim_city') }}
union all
select state, {{ match_key('survey_name') }} as match_key, city_code
from {{ ref('city_aliases') }}
