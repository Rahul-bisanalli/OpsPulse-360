SELECT
    payload ->> 'warehouse_id' AS warehouse_id,
    payload ->> 'product_id' AS product_id,
    concat(payload ->> 'warehouse_id', ':', payload ->> 'product_id') AS inventory_key,
    (payload ->> 'available_qty')::integer AS available_qty,
    (payload ->> 'reserved_qty')::integer AS reserved_qty,
    (payload ->> 'reorder_level')::integer AS reorder_level,
    (payload ->> 'updated_at')::timestamptz AS updated_at
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'inventory'
