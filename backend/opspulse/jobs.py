"""Command-line entry point for scheduled analytics and automation jobs."""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from typing import Any

import psycopg

from opspulse.intelligence import (
    detect_revenue_anomaly,
    evaluate_alert_rules,
    generate_forecasts,
)


def run_job(job_name: str, action: Callable[[psycopg.Connection[Any]], int | bool]) -> int:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL must be configured")
    with psycopg.connect(database_url, autocommit=True) as connection:
        run_id = connection.execute(
            """
            INSERT INTO bronze.pipeline_runs (pipeline_name, status)
            VALUES (%s, 'RUNNING') RETURNING run_id
            """,
            (job_name,),
        ).fetchone()[0]
        try:
            result = action(connection)
        except (psycopg.Error, ValueError, RuntimeError) as exc:
            connection.execute(
                """
                UPDATE bronze.pipeline_runs
                SET status = 'FAILED', finished_at = now(), error_message = %s
                WHERE run_id = %s
                """,
                (str(exc)[:2000], run_id),
            )
            raise
        processed = int(result)
        connection.execute(
            """
            UPDATE bronze.pipeline_runs
            SET status = 'SUCCESS', finished_at = now(), records_processed = %s
            WHERE run_id = %s
            """,
            (processed, run_id),
        )
    return processed


def main() -> None:
    actions: dict[str, Callable[[psycopg.Connection[Any]], int | bool]] = {
        "forecast": generate_forecasts,
        "anomalies": detect_revenue_anomaly,
        "alerts": evaluate_alert_rules,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", choices=sorted(actions))
    args = parser.parse_args()
    processed = run_job(args.job, actions[args.job])
    print(f"{args.job} completed; processed={processed}")


if __name__ == "__main__":
    main()
