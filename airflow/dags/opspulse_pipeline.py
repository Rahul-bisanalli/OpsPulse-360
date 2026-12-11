from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    dag_id="opspulse_batch_intelligence",
    description="Load synthetic source data, build tested marts, forecast, detect anomalies, and evaluate alerts.",
    start_date=datetime(2026, 1, 1),
    schedule="@hourly",
    catchup=False,
    max_active_runs=1,
    tags=["opspulse", "analytics"],
) as dag:
    generate_and_load = BashOperator(
        task_id="generate_and_load_sources",
        bash_command=(
            "python -m opspulse.generator --out-dir /opt/airflow/data/generated "
            "&& python -m opspulse.loader --input-dir /opt/airflow/data/generated"
        ),
    )
    archive_bronze = BashOperator(
        task_id="archive_bronze_raw_data",
        bash_command="python -m opspulse.archive",
    )
    build_models = BashOperator(
        task_id="dbt_build_and_test",
        bash_command="dbt build --project-dir /opt/airflow/dbt --profiles-dir /opt/airflow/dbt",
    )
    forecast = BashOperator(
        task_id="generate_seven_day_forecasts",
        bash_command="python -m opspulse.jobs forecast",
    )
    anomalies = BashOperator(
        task_id="detect_anomalies",
        bash_command="python -m opspulse.jobs anomalies",
    )
    alerts = BashOperator(
        task_id="evaluate_business_alerts",
        bash_command="python -m opspulse.jobs alerts",
    )

    generate_and_load >> archive_bronze >> build_models >> forecast >> anomalies >> alerts
