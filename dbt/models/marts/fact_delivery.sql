SELECT
    delivery.order_id,
    orders.customer_id,
    orders.product_id,
    orders.warehouse_id,
    delivery.pickup_ts::date AS date_day,
    to_char(delivery.pickup_ts::date, 'YYYYMMDD')::integer AS date_key,
    delivery.partner,
    delivery.pickup_ts,
    delivery.expected_delivery_ts,
    delivery.actual_delivery_ts,
    extract(epoch FROM (delivery.actual_delivery_ts - delivery.pickup_ts)) / 3600.0 AS delivery_hours,
    delivery.actual_delivery_ts > delivery.expected_delivery_ts AS sla_breached,
    delivery.status
FROM {{ ref('stg_delivery') }} AS delivery
LEFT JOIN {{ ref('stg_orders') }} AS orders USING (order_id)
