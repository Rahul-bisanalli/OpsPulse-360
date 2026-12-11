SELECT
    payload ->> 'order_id' AS order_id,
    payload ->> 'partner' AS partner,
    (payload ->> 'pickup_time')::timestamptz AS pickup_ts,
    (payload ->> 'expected_delivery')::timestamptz AS expected_delivery_ts,
    (payload ->> 'actual_delivery')::timestamptz AS actual_delivery_ts,
    lower(payload ->> 'status') AS status
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'delivery'
