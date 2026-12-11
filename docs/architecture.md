# OpsPulse 360 Architecture

## Runtime flow

```mermaid
flowchart LR
  GEN[Python synthetic generator] --> CSV[7 domain CSV files]
  CSV --> LOAD[Bronze loader]
  LOAD --> PG[(PostgreSQL: bronze.source_records)]
  SIM[Live event simulator] --> RP[Redpanda Kafka-compatible topics]
  RP --> CON[Python consumer]
  CON --> EVT[(bronze.events: event-id unique)]
  CON --> LIVE[(bronze.live_metrics: 15-minute event-time windows)]
  PG --> DBT[dbt staging + intermediate + marts]
  EVT --> ARCH[Airflow Bronze archive task]
  PG --> DBT
  ARCH --> LOCAL[Local immutable JSONL partitions]
  ARCH --> S3[(AWS S3 Bronze prefix, when configured)]
  DBT --> GOLD[(Gold star schema + marts)]
  GOLD --> ML[7-day baseline forecasts + anomaly drivers]
  EVT --> RULES[Four configurable alert rules]
  GOLD --> RULES
  RULES --> ALERTS[(gold.alerts + notification logs)]
  RULES --> SLACK[Slack webhook]
  GOLD --> API[FastAPI + JWT/RBAC]
  LIVE --> API
  ALERTS --> API
  API --> WEB[React dashboard]
```

The local event-time policy accepts events up to 15 minutes behind wall-clock time into the current 15-minute metrics window. Older events are still recorded in Bronze with `is_late=true`, but do not change current live metrics. The consumer writes the event transactionally before committing its Kafka offset; the `event_id` primary key makes at-least-once redelivery safe.

Bronze source rows use `(source_name, source_record_id)` as an idempotency key. The archive job exports new records using per-domain watermarks, deterministic content-addressed JSONL object names, and a local partitioned archive; when `S3_BRONZE_BUCKET` is configured, it mirrors the same batches to S3. Watermarks advance only after all batch writes succeed. Configure an S3 lifecycle policy to control retention and cost.

## Medallion and serving model

- **Bronze:** source JSON payloads, raw events, delivery attempts, stream state, job history, and archive cursors.
- **Silver:** dbt typed source models and order-enrichment model.
- **Gold:** dimensions, facts, marketing performance, forecasts, anomaly explanations, and alerts.
- **Serving:** FastAPI reads Gold and operational tables. The frontend polls stream metrics every three seconds on the real-time page.

Marketing campaign revenue is an estimate, not deterministic attribution: conversions are multiplied by average same-day order value because the required order source does not include `campaign_id`. Treat the resulting ROAS/ROI as an indicative proxy; production attribution requires campaign/order linkage or an explicit attribution model.

## Logical model / ERD

```mermaid
erDiagram
  SOURCE_RECORDS {
    text source_name PK
    text source_record_id PK
    jsonb payload
    timestamptz ingested_at
  }
  EVENTS {
    text event_id PK
    text event_type
    timestamptz event_ts
    jsonb payload
    boolean is_late
  }
  DIM_CUSTOMER {
    text customer_id PK
    text segment
    text state
  }
  DIM_PRODUCT {
    text product_id PK
    text category
    numeric cost
    numeric selling_price
  }
  DIM_WAREHOUSE {
    text warehouse_id PK
  }
  DIM_DATE {
    integer date_key PK
    date date_day
  }
  FACT_ORDERS {
    text order_id PK
    integer date_key FK
    text customer_id FK
    text product_id FK
    text warehouse_id FK
    numeric revenue
    numeric margin
  }
  FACT_INVENTORY {
    text inventory_key PK
    text product_id FK
    text warehouse_id FK
    integer available_qty
    numeric days_of_inventory
  }
  FACT_DELIVERY {
    text order_id PK
    integer date_key FK
    text partner
    boolean sla_breached
  }
  FORECASTS {
    text model_name PK
    text target_metric PK
    date forecast_date PK
    numeric forecast_value
  }
  ALERTS {
    bigint alert_id PK
    text dedupe_key UK
    text severity
    text status
  }
  DIM_CUSTOMER ||--o{ FACT_ORDERS : places
  DIM_PRODUCT ||--o{ FACT_ORDERS : describes
  DIM_WAREHOUSE ||--o{ FACT_ORDERS : fulfills
  DIM_DATE ||--o{ FACT_ORDERS : dates
  DIM_PRODUCT ||--o{ FACT_INVENTORY : stocked
  DIM_WAREHOUSE ||--o{ FACT_INVENTORY : stores
  DIM_DATE ||--o{ FACT_DELIVERY : dates
```

### Grain and KPI rules

| Model / measure | Grain or definition |
|---|---|
| `fact_orders` | One row per order. Revenue is the provided order amount; product cost is unit cost × quantity; margin is revenue − product cost. Cancelled and failed-payment orders are excluded from realized sales KPIs. |
| `fact_inventory` | One row per warehouse/product inventory snapshot. `days_of_inventory` = available units ÷ average daily units sold over 30 days; null when there is no recent demand. |
| `fact_delivery` | One row per delivered/in-transit order delivery. SLA breach means actual delivery is later than expected delivery. |
| `mart_marketing_performance` | One row per campaign/day. CTR = clicks/impressions; conversion = conversions/clicks; CAC = spend/conversions; estimated ROAS and ROI use the documented estimated-attribution proxy. |
| Forecast | Trailing-mean forecast for daily revenue/units, globally and by product/warehouse for demand rules; next seven calendar days. Bounds are mean ± 1.96 sample standard deviations, floored at zero. |
| Revenue anomaly | Daily revenue scored against recent historical mean and population deviation; flag absolute z-score ≥ 2.5 or a material configured drop below 75% of baseline. Drivers show low-revenue warehouse/category groups, not proof of causation. |

## Local services

The default Compose profile includes PostgreSQL, Redpanda, Redpanda Console, FastAPI, the Python stream processor, and the static React app. Add `--profile orchestration` to start the Airflow webserver and scheduler. Redpanda is a single-node local development broker, not a high-availability production topology.
