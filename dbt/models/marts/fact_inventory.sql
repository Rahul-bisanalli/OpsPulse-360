WITH recent_sales AS (
    SELECT warehouse_id, product_id, sum(units) AS units_sold_30d
    FROM {{ ref('fact_orders') }}
    WHERE date_day >= current_date - 30
      AND status NOT IN ('cancelled', 'payment_failed')
    GROUP BY warehouse_id, product_id
)
SELECT
    inventory.inventory_key,
    inventory.updated_at::date AS date_day,
    to_char(inventory.updated_at::date, 'YYYYMMDD')::integer AS date_key,
    inventory.warehouse_id,
    inventory.product_id,
    inventory.available_qty,
    inventory.reserved_qty,
    inventory.reorder_level,
    greatest(inventory.reorder_level - inventory.available_qty, 0) AS reorder_qty,
    inventory.available_qty < inventory.reorder_level AS below_reorder_level,
    coalesce(recent_sales.units_sold_30d, 0) AS units_sold_30d,
    coalesce(recent_sales.units_sold_30d, 0)::numeric / 30 AS average_daily_units_sold,
    inventory.available_qty::numeric
        / nullif(coalesce(recent_sales.units_sold_30d, 0)::numeric / 30, 0) AS days_of_inventory,
    coalesce(recent_sales.units_sold_30d, 0)::numeric
        / nullif(inventory.available_qty + inventory.reserved_qty, 0) AS turnover_30d
FROM {{ ref('stg_inventory') }} AS inventory
LEFT JOIN recent_sales USING (warehouse_id, product_id)
