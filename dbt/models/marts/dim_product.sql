SELECT
    product_id,
    category,
    brand,
    cost,
    selling_price,
    supplier_id
FROM {{ ref('stg_products') }}
