select distinct state, city_name
from {{ ref('selected_price') }}
where city_code is null
