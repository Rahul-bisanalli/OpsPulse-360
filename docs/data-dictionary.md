# OpsPulse 360 Data Dictionary

All timestamps are stored/normalized as UTC `timestamptz` in analytical models. Generated source files retain the assignment field names and use ISO-8601 timestamps.

## Source datasets

| Dataset | Field | Type / meaning |
|---|---|---|
| Orders | order_id | String; unique order business key. |
| Orders | customer_id | String; customer reference. |
| Orders | product_id | String; product reference. |
| Orders | warehouse_id | String; fulfillment warehouse reference. |
| Orders | timestamp | ISO-8601 order event time. |
| Orders | quantity | Integer; units purchased, positive. |
| Orders | amount | Decimal; total order amount. |
| Orders | status | String; delivered, shipped, pending, cancelled, or payment_failed. |
| Customers | customer_id | String; unique customer business key. |
| Customers | city / state | String; customer location. |
| Customers | segment | String; Consumer, Business, or Premium. |
| Customers | registration_date | Date the customer registered. |
| Products | product_id | String; unique product business key. |
| Products | category / brand | String; product classification and brand. |
| Products | cost / selling_price | Decimal currency amounts per unit. |
| Products | supplier_id | String; supplier business key. |
| Inventory | warehouse_id / product_id | String pair; warehouse/product snapshot key. |
| Inventory | available_qty / reserved_qty | Integer units available and reserved. |
| Inventory | reorder_level | Integer replenishment threshold. |
| Inventory | updated_at | ISO-8601 snapshot time. |
| Delivery | order_id | String; order business key. |
| Delivery | partner | String; carrier/delivery partner. |
| Delivery | pickup_time / expected_delivery / actual_delivery | ISO-8601 timestamps. |
| Delivery | status | String; delivered or delayed in generated batches. |
| Support | ticket_id | String; unique support ticket key. |
| Support | customer_id / order_id | String references. |
| Support | issue_type / priority | String ticket classification and urgency. |
| Support | created_at / resolved_at | ISO-8601 timestamps; resolved_at may be blank. |
| Marketing | campaign_id | String campaign key. |
| Marketing | date | Campaign activity date. |
| Marketing | channel | Search, Social, Email, or Affiliate. |
| Marketing | spend | Decimal currency amount. |
| Marketing | impressions / clicks / conversions | Nonnegative integer funnel counts. |

## Operational and analytical fields

| Table | Field | Meaning |
|---|---|---|
| `bronze.source_records` | `source_name`, `source_record_id` | Composite idempotency key for each raw source row. |
| `bronze.events` | `event_id` | Persistent stream deduplication key. |
| `bronze.events` | `event_ts`, `ingested_at`, `is_late` | Event time, receipt time, and whether event time was more than 15 minutes late. |
| `bronze.live_metrics` | `metric_key`, `metric_value` | JSON counters/amounts for one 15-minute event-time window. |
| `gold.fact_orders` | `revenue`, `product_cost`, `margin` | Order amount, extended product cost, and gross margin estimate. |
| `gold.fact_inventory` | `reorder_qty` | `max(reorder_level - available_qty, 0)`. |
| `gold.fact_inventory` | `days_of_inventory` | Available inventory divided by trailing 30-day average daily units; null if demand is zero. |
| `gold.fact_inventory` | `turnover_30d` | Trailing-30-day units divided by current available plus reserved units; a simplified inventory-turnover proxy. |
| `gold.fact_delivery` | `sla_breached` | Actual delivery later than expected delivery. |
| `gold.forecasts` | `forecast_value`, `lower_bound`, `upper_bound` | Seven-day trailing-mean point forecast and uncertainty bounds. |
| `gold.anomalies` | `drivers`, `recommended_action` | JSON driver evidence and action suggestion; not causal attribution. |
| `gold.alerts` | `severity`, `status`, `dedupe_key` | Alert urgency, lifecycle state, and idempotent rule key. |
| `bronze.notification_logs` | `outcome`, `response_detail` | Slack dispatch status and response/failure detail. |
| `bronze.pipeline_runs` | `status`, `records_processed`, `error_message` | Orchestration run history. |
