SELECT
    payload ->> 'product_id' AS product_id,
    initcap(payload ->> 'category') AS category,
    payload ->> 'brand' AS brand,
    (payload ->> 'cost')::numeric(12, 2) AS cost,
    (payload ->> 'selling_price')::numeric(12, 2) AS selling_price,
    payload ->> 'supplier_id' AS supplier_id
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'products'
