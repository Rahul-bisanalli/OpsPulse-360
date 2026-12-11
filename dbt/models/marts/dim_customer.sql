SELECT
    customer_id,
    city,
    state,
    segment,
    registration_date
FROM {{ ref('stg_customers') }}
