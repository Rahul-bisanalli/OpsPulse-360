SELECT
    payload ->> 'order_id' AS order_id,
    payload ->> 'customer_id' AS customer_id,
    payload ->> 'product_id' AS product_id,
    payload ->> 'warehouse_id' AS warehouse_id,
    (payload ->> 'timestamp')::timestamptz AS order_ts,
    (payload ->> 'quantity')::integer AS quantity,
    (payload ->> 'amount')::numeric(12, 2) AS amount,
    lower(payload ->> 'status') AS status
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'orders'
