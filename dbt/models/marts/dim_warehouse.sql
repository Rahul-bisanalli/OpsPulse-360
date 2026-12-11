SELECT warehouse_id
FROM (
    SELECT warehouse_id FROM {{ ref('stg_inventory') }}
    UNION
    SELECT warehouse_id FROM {{ ref('stg_orders') }}
) AS warehouses
WHERE warehouse_id IS NOT NULL
