WITH daily_order_value AS (
    SELECT date_day, sum(revenue) / nullif(count(*), 0) AS average_order_value
    FROM {{ ref('fact_orders') }}
    WHERE status NOT IN ('cancelled', 'payment_failed')
    GROUP BY date_day
)
SELECT
    marketing_key,
    campaign_id,
    campaign_date,
    channel,
    spend,
    impressions,
    clicks,
    conversions,
    clicks::numeric / nullif(impressions, 0) AS click_through_rate,
    conversions::numeric / nullif(clicks, 0) AS conversion_rate,
    spend / nullif(conversions, 0) AS customer_acquisition_cost,
    conversions * coalesce(daily_order_value.average_order_value, 0) AS estimated_attributed_revenue,
    conversions * coalesce(daily_order_value.average_order_value, 0) / nullif(spend, 0) AS estimated_roas,
    (conversions * coalesce(daily_order_value.average_order_value, 0) - spend)
        / nullif(spend, 0) AS estimated_roi
FROM {{ ref('stg_marketing') }} AS marketing
LEFT JOIN daily_order_value ON daily_order_value.date_day = marketing.campaign_date
