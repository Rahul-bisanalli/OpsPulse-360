SELECT
    orders.order_id,
    orders.customer_id,
    orders.product_id,
    orders.warehouse_id,
    orders.order_ts,
    orders.quantity,
    orders.amount,
    products.cost * orders.quantity AS product_cost,
    orders.amount - (products.cost * orders.quantity) AS gross_margin,
    orders.status
FROM {{ ref('stg_orders') }} AS orders
LEFT JOIN {{ ref('stg_products') }} AS products USING (product_id)
