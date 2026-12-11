WITH date_bounds AS (
    SELECT
        min(order_ts::date) AS first_date,
        max(order_ts::date) AS last_date
    FROM {{ ref('stg_orders') }}
)
SELECT
    date_value::date AS date_day,
    to_char(date_value::date, 'YYYYMMDD')::integer AS date_key,
    extract(year FROM date_value)::integer AS year,
    extract(quarter FROM date_value)::integer AS quarter,
    extract(month FROM date_value)::integer AS month,
    extract(day FROM date_value)::integer AS day_of_month,
    extract(isodow FROM date_value)::integer AS day_of_week,
    to_char(date_value::date, 'Dy') AS day_name,
    date_value::date = current_date AS is_today
FROM date_bounds,
LATERAL generate_series(first_date, last_date, interval '1 day') AS dates(date_value)
