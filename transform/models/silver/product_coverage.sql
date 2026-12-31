select distinct
    products.product_code,
    files.covered_from,
    files.covered_to
from (
    select distinct product, source_sha256
    from {{ source('bronze', 'price') }}
) as found
inner join {{ source('bronze', 'source_file') }} as files on found.source_sha256 = files.sha256
inner join {{ ref('dim_product') }} as products on found.product = products.survey_name
