# OpsPulse 360 Acceptance Criteria

| Layer | Acceptance check |
|---|---|
| Synthetic sources | The seeded generator writes all seven required CSVs with exact required columns, related IDs, reproducible content for the same seed/as-of date, and controlled stockout, delivery, payment, and revenue/conversion scenarios. |
| Streaming | The simulator publishes order/payment/delivery/inventory events to domain topics. Replaying a duplicate `event_id` does not double-count; records older than 15 minutes remain in Bronze as late and do not alter current live windows. |
| Bronze/archive | Source rows and events are append-only and idempotent. Local JSONL partitions are written; with an S3 bucket and task credentials, the same partitioned content is mirrored to S3 and watermarks advance only after successful writes. |
| Silver/Gold | `dbt build` creates typed staging models and documented dimensions/facts/marts; generic and singular tests cover uniqueness, nulls, accepted values, referential integrity, positive quantities/amounts, inventory ranges, and marketing funnel counts. |
| Analytics | Sales/customer/inventory/delivery/marketing endpoints use documented formulas. Forecast jobs persist at least seven future dates for revenue/units and product/warehouse demand. Anomaly rows expose a score, drivers, and a recommended action. |
| Alerts | All four rules are configurable and idempotently persisted. Alerts support OPEN → ACKNOWLEDGED → RESOLVED; Slack outcomes, failures, or missing configuration are recorded. |
| Backend | FastAPI OpenAPI is available; protected endpoints require a signed token; role tests prove missing tokens are rejected and executive users cannot perform operations-only alert actions. Paginated endpoints report total count. |
| Frontend | Executive and operations experiences, real-time polling, sales/customer/inventory/delivery/marketing, forecast/anomaly, alert actions, and pipeline/stream health consume backend data. |
| Delivery | Compose starts the local stack; CI runs Python tests/lint, dbt parse, Compose validation, and frontend production build. AWS deployment uses task-definition templates and an OIDC-based GitHub Actions workflow. |

Database-backed acceptance checks require a running Docker engine/PostgreSQL and broker. They were not run in the current environment because the Docker Desktop engine was unavailable. The verified checks and exact commands are summarized in the project README.
