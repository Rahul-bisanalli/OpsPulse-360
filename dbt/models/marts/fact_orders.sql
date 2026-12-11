SELECT
    orders.order_id,
    orders.    order_ts,
    orders.order_ts::date AS date_day,
    to_char(orders.order_ts::date, 'YYYYMMDD')::integer AS date_key,
    orders.customer_id,
    orders.product_id,
    orders.warehouse_id,
    orders.quantity AS units,
    orders.amount AS revenue,
    orders.product_cost,
    orders.gross_margin AS margin,
    orders.status
FROM {{ ref('int_order_enriched') }} AS orders
