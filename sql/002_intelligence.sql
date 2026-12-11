CREATE TABLE IF NOT EXISTS gold.forecasts (
    model_name TEXT NOT NULL,
    target_metric TEXT NOT NULL,
    product_id TEXT NOT NULL DEFAULT '*',
    warehouse_id TEXT NOT NULL DEFAULT '*',
    forecast_date DATE NOT NULL,
    forecast_value NUMERIC(18, 2) NOT NULL,
    lower_bound NUMERIC(18, 2) NOT NULL,
    upper_bound NUMERIC(18, 2) NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (model_name, target_metric, product_id, warehouse_id, forecast_date)
);

CREATE TABLE IF NOT EXISTS gold.anomalies (
    anomaly_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metric_name TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    actual_value NUMERIC(18, 4) NOT NULL,
    expected_value NUMERIC(18, 4) NOT NULL,
    score NUMERIC(12, 4) NOT NULL,
    drivers JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommended_action TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (metric_name, observed_at)
);

CREATE TABLE IF NOT EXISTS gold.alerts (
    alert_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_name TEXT NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    status TEXT NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS bronze.notification_logs (
    notification_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id BIGINT NOT NULL REFERENCES gold.alerts(alert_id),
    channel TEXT NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    outcome TEXT NOT NULL CHECK (outcome IN ('SENT', 'FAILED', 'NOT_CONFIGURED')),
    response_detail TEXT
);

CREATE TABLE IF NOT EXISTS bronze.pipeline_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pipeline_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    records_processed BIGINT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS bronze.archive_watermarks (
    dataset_name TEXT PRIMARY KEY,
    cursor_ingested_at TIMESTAMPTZ NOT NULL,
    cursor_id TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

