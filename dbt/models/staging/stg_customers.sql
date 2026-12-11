SELECT
    payload ->> 'customer_id' AS customer_id,
    initcap(payload ->> 'city') AS city,
    upper(payload ->> 'state') AS state,
    initcap(payload ->> 'segment') AS segment,
    (payload ->> 'registration_date')::date AS registration_date
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'customers'
