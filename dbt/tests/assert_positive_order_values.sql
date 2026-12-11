SELECT order_id
FROM {{ ref('stg_orders') }}
WHERE quantity <= 0 OR amount < 0
