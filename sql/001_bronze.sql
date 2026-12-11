CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS bronze.source_records (
    source_name TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_name, source_record_id)
);

CREATE INDEX IF NOT EXISTS ix_bronze_source_records_name
    ON bronze.source_records (source_name, ingested_at DESC);

CREATE TABLE IF NOT EXISTS bronze.events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    event_ts TIMESTAMPTZ NOT NULL,
    schema_version INTEGER NOT NULL,
    source TEXT NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_late BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS ix_bronze_events_type_ts
    ON bronze.events (event_type, event_ts DESC);

CREATE TABLE IF NOT EXISTS bronze.live_metrics (
    metric_key TEXT PRIMARY KEY,
    metric_value JSONB NOT NULL,
    window_started_at TIMESTAMPTZ NOT NULL,
    window_ended_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

