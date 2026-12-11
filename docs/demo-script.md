# Suggested 10–15 Minute Demo

## Before the session

1. Copy `.env.example` to `.env`; set distinct local demo passwords and a sufficiently random local `JWT_SECRET`. Add `SLACK_WEBHOOK_URL` only if you intend to send a real test notification.
2. Start the Docker engine. Run `docker compose up --build -d`.
3. Generate and load fixtures with the README commands. If running Airflow, start the orchestration profile and trigger `opspulse_batch_intelligence`.
4. Start the live simulator and confirm new messages and metrics appear in Redpanda Console/API.

## Run of show

| Time | Demo |
|---|---|
| 0:00–1:00 | State the retail operations problem and the measurable decisions OpsPulse supports. |
| 1:00–2:30 | Show architecture and explain the event and batch paths, Bronze retention, dbt layers, and Gold star model. |
| 2:30–4:00 | Show the generator’s seven files and event envelopes; note duplicates, late events, stockouts, SLA spikes, and controlled revenue/payment anomalies. |
| 4:00–5:30 | Show Redpanda topics and the Python consumer; explain event IDs, idempotent writes, and the 15-minute late-event policy. |
| 5:30–7:00 | Show Airflow DAG tasks and dbt tests; inspect Gold orders/inventory/delivery and marketing marts. |
| 7:00–9:00 | Sign in as Executive, review business KPIs and trends, then open forecasts/anomalies and explain the drivers and action recommendation. |
| 9:00–11:00 | Sign in as Operations, inspect at-risk inventory and delivery, acknowledge/resolve an alert, and show notification delivery logs. |
| 11:00–12:30 | Keep the event simulator running and show the live page updating from the processed database metrics. |
| 12:30–14:00 | Show pipeline health/data quality, CI checks, AWS deployment mapping, cost trade-offs, and a concise next-step improvement. |

If Slack or AWS credentials are unavailable, show the persisted notification outcome as `NOT_CONFIGURED` and demonstrate the local pipeline; do not claim a real external delivery or deployment occurred.
