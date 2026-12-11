SELECT marketing_key
FROM {{ ref('stg_marketing') }}
WHERE impressions < 0
   OR clicks < 0
   OR conversions < 0
   OR clicks > impressions
   OR conversions > clicks
