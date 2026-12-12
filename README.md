# OpsPulse 360

OpsPulse 360 is a local-first retail and supply-chain analytics platform with synthetic data, streaming ingestion, a tested analytical warehouse, forecasts, anomaly explanations, alerts, APIs, and dashboards.

## Architecture

```text
Synthetic generator (7 CSV datasets + event JSONL)
             |
             +--> PostgreSQL append-only Bronze source records
             |
             +--> Redpanda topics --> Python stream consumer
                                      | event-id deduplication
                                      +--> Bronze events + live metrics
             |
             +--> dbt staging / intermediate / Gold marts
             +--> Airflow scheduled jobs
                                      |
                         FastAPI --> React app
```

Local development uses PostgreSQL, Redpanda, Python, dbt Core, Airflow, FastAPI, and React. AWS deployment maps PostgreSQL to RDS, raw Bronze objects to S3, container workloads to ECS/Fargate, and the static frontend to S3/CloudFront. Kafka-compatible managed streaming and managed Airflow are optional cloud upgrades with additional cost; see [AWS deployment guide](./docs/aws-deployment.md).

## Local setup

Prerequisites: Docker Desktop with Compose, Python 3.11+, and Node.js 20+ for local frontend development.

1. Copy `.env.example` to `.env`. Replace placeholder passwords and secrets with local-only values; add a Slack webhook only if you want to test real notifications.
2. Install Python dependencies: `python -m pip install -e ".[dev]"`.
3. Start the local stack: `docker compose up --build -d`. This starts Postgres, Redpanda, its Console, the API, stream processor, and frontend.
4. Generate deterministic sample files: `python -m opspulse.generator --out-dir data/generated`.
5. Load the source files into Bronze: `docker compose run --rm -v .:/workspace:ro api python -m opspulse.loader --input-dir /workspace/data/generated`.
6. To exercise duplicate and late fixtures, publish them without timestamp rewriting: `docker compose run --rm -v .:/workspace:ro api python -m opspulse.streaming publish-file --events /workspace/data/generated/events.jsonl`. Then start live events in another terminal: `docker compose run --rm api python -m opspulse.streaming produce-live --brokers redpanda:9092` (Ctrl+C to stop).
7. Open the app at `http://localhost:3000`, API docs at `http://localhost:8000/docs`, and Redpanda Console at `http://localhost:8080`. Log in with username `executive` or `operations` and the corresponding password set in `.env`.
8. Start scheduled orchestration when needed: `docker compose --profile orchestration up --build -d airflow-init airflow-webserver airflow-scheduler`; open Airflow at `http://localhost:8081` using the local Airflow credentials in `.env`.
9. Run tests: `python -m unittest discover -s backend/tests -t backend -v` and `ruff check backend/opspulse backend/tests airflow/dags`. In PowerShell, set `$env:DBT_PASSWORD = "your-local-postgres-password"` before `dbt parse --project-dir dbt --profiles-dir dbt`. Build the frontend with `Set-Location frontend; npm ci; npm run build`.

The generator defaults to a fixed as-of date and seed so output is reproducible. Pass `--seed` or `--as-of YYYY-MM-DD` to vary it. Generated source files and local Bronze archives are excluded from version control. The batch archiver writes to `data/bronze`; set `S3_BRONZE_BUCKET` in the Airflow environment to additionally write to S3 using the task's AWS credentials/role.

## GitHub Actions automation

The CI workflow runs backend tests/lint, dbt and Compose validation, frontend typecheck/build, and an end-to-end data pipeline integration in parallel on pushes and pull requests. After all checks pass, a matrix job builds the API/stream processor, Airflow, and frontend Docker images without publishing them. The integration job starts disposable PostgreSQL and Redpanda services, exercises Bronze loading/archiving, dbt warehouse builds/tests, intelligence jobs, and event streaming/deduplication, then removes its containers and volumes. It uses no AWS resources and does not persist data between runs. CI can also be started manually from the Actions tab.

The integration job validates the pipeline; it is not the always-on streaming runtime. For ongoing hourly batch orchestration and continuous event processing, run the Airflow scheduler and stream processor in the local Docker Compose stack or another persistent environment. AWS deployment remains a separate, manually triggered workflow.

To reset the local database and Redpanda broker and start over, run `docker compose down -v` and then repeat setup. **This deletes the local PostgreSQL and Redpanda volumes and all loaded data/events.**

## Data contracts

CSV files preserve the seven required assignment datasets and field names. Live event envelopes carry `event_id`, `event_type`, `event_ts`, `schema_version`, `source`, and `payload`. Bronze event storage is append-only; a primary key on `event_id` makes consumer retries idempotent. Event time is retained separately from ingestion time so delayed records can be identified and replayed.

## Configuration and security

All service configuration is environment-driven. `.env.example` contains local-only values and placeholders, never production credentials. Do not commit `.env`, Slack webhook URLs, cloud credentials, or generated customer-like data.

## Status

Implemented: deterministic seven-domain source generation; append-only Bronze source/event storage; Kafka-compatible producer/consumer with persistent deduplication, 15-minute event-time windows, and late-event retention; local/S3 Bronze archiving; dbt staging and star-schema marts with quality tests; statistical forecasts, anomaly scoring with driver evidence, and four configurable alert rules; Slack delivery logs; FastAPI JWT/RBAC endpoints; React dashboards; Airflow DAGs; Docker Compose; CI/CD; and AWS architecture/cost guidance. See [acceptance criteria](./docs/acceptance-criteria.md), [architecture](./docs/architecture.md), [data dictionary](./docs/data-dictionary.md), [interview prep](./docs/interview-prep.md), and [demo script](./docs/demo-script.md).

**Validation limitation:** Docker Compose syntax is valid, but the Docker engine was unavailable in the build environment, so service startup and database-backed integration flows could not be exercised here. No AWS credentials were provided, so deployment remains documented rather than performed.
