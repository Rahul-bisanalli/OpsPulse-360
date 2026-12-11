SELECT inventory_key
FROM {{ ref('stg_inventory') }}
WHERE available_qty < 0
   OR reserved_qty < 0
   OR reorder_level < 0
