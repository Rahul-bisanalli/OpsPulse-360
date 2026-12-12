"""Forecasting, anomaly scoring, and automated business-rule evaluation."""

from __future__ import annotations

import json
import os
import statistics
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

import psycopg
from psycopg.types.json import Jsonb


def forecast_series(
    values: Sequence[float], start_date: date, horizon: int = 7, lookback: int = 7
) -> list[dict[str, Any]]:
    """Project a transparent trailing-mean baseline with uncertainty bounds."""
    if horizon < 1:
        raise ValueError("horizon must be at least one day")
    if not values:
        raise ValueError("at least one historical observation is required")
    baseline_values = [float(value) for value in values[-lookback:]]
    mean = statistics.fmean(baseline_values)
    deviation = statistics.stdev(baseline_values) if len(baseline_values) > 1 else 0.0
    margin = 1.96 * deviation
    return [
        {
            "forecast_date": start_date + timedelta(days=offset),
            "forecast_value": max(0.0, mean),
            "lower_bound": max(0.0, mean - margin),
            "upper_bound": max(0.0, mean + margin),
        }
        for offset in range(1, horizon + 1)
    ]


def z_score_anomaly(history: Sequence[float], actual: float) -> dict[str, float | bool]:
    """Score a new value against historical mean and population deviation."""
    if len(history) < 3:
        raise ValueError("at least three historical observations are required")
    expected = statistics.fmean(history)
    deviation = statistics.pstdev(history)
    score = (actual - expected) / deviation if deviation else (10.0 if actual != expected else 0.0)
    return {"expected": expected, "score": score, "is_anomaly": abs(score) >= 2.5}


def _send_slack(webhook_url: str, message: str) -> tuple[str, str | None]:
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps({"text": message}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            if 200 <= response.status < 300:
                return "SENT", None
            return "FAILED", f"Slack returned HTTP {response.status}"
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        return "FAILED", str(exc)[:1000]


def _create_alert(
    connection: psycopg.Connection[Any],
    rule_name: str,
    dedupe_key: str,
    severity: str,
    title: str,
    message: str,
    details: dict[str, Any],
    slack_webhook: str | None,
) -> bool:
    with connection.transaction():
        row = connection.execute(
            """
            INSERT INTO gold.alerts
                (rule_name, dedupe_key, severity, title, message, details)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (dedupe_key) DO NOTHING
            RETURNING alert_id
            """,
            (rule_name, dedupe_key, severity, title, message, Jsonb(details)),
        ).fetchone()
    if row is None:
        return False
    alert_id = row[0]
    if not slack_webhook:
        outcome, detail = "NOT_CONFIGURED", "SLACK_WEBHOOK_URL is not configured"
    else:
        outcome, detail = _send_slack(slack_webhook, f"[{severity}] {title}: {message}")
    with connection.transaction():
        connection.execute(
            """
            INSERT INTO bronze.notification_logs (alert_id, channel, outcome, response_detail)
            VALUES (%s, 'slack', %s, %s)
            """,
            (alert_id, outcome, detail),
        )
    return True


def generate_forecasts(connection: psycopg.Connection[Any], horizon: int = 7) -> int:
    rows = connection.execute(
        """
        SELECT date_day, sum(revenue)::float, sum(units)::float
        FROM gold.fact_orders
        WHERE status NOT IN ('cancelled', 'payment_failed')
        GROUP BY date_day
        ORDER BY date_day
        """
    ).fetchall()
    if not rows:
        raise ValueError("No Gold order history is available for forecasting")
    scoped_units = connection.execute(
        """
        SELECT product_id, warehouse_id, date_day, sum(units)::float
        FROM gold.fact_orders
        WHERE status NOT IN ('cancelled', 'payment_failed')
        GROUP BY product_id, warehouse_id, date_day
        ORDER BY product_id, warehouse_id, date_day
        """
    ).fetchall()
    first_day = rows[0][0]
    last_day = rows[-1][0]
    calendar_days = [
        first_day + timedelta(days=offset)
        for offset in range((last_day - first_day).days + 1)
    ]
    revenue_by_day = {row[0]: row[1] for row in rows}
    units_by_day = {row[0]: row[2] for row in rows}
    projections = [
        (
            "revenue",
            "*",
            "*",
            forecast_series([revenue_by_day.get(day, 0.0) for day in calendar_days], date.today(), horizon),
        ),
        (
            "units",
            "*",
            "*",
            forecast_series([units_by_day.get(day, 0.0) for day in calendar_days], date.today(), horizon),
        ),
    ]
    scopes: dict[tuple[str, str], dict[date, float]] = {}
    for product_id, warehouse_id, order_day, units in scoped_units:
        scopes.setdefault((product_id, warehouse_id), {})[order_day] = units
    for (product_id, warehouse_id), daily_units in scopes.items():
        scope_days = [day for day in calendar_days if day >= min(daily_units)]
        if scope_days:
            projections.append(
                (
                    "units",
                    product_id,
                    warehouse_id,
                    forecast_series(
                        [daily_units.get(day, 0.0) for day in scope_days],
                        date.today(),
                        horizon,
                    ),
                )
            )
    with connection.transaction():
        for target, product_id, warehouse_id, forecasts in projections:
            for forecast in forecasts:
                connection.execute(
                    """
                    INSERT INTO gold.forecasts
                        (model_name, target_metric, product_id, warehouse_id,
                         forecast_date, forecast_value, lower_bound, upper_bound)
                    VALUES ('trailing_mean_v1', %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (model_name, target_metric, product_id, warehouse_id, forecast_date)
                    DO UPDATE SET forecast_value = EXCLUDED.forecast_value,
                                  lower_bound = EXCLUDED.lower_bound,
                                  upper_bound = EXCLUDED.upper_bound,
                                  generated_at = now()
                    """,
                    (
                        target,
                        product_id,
                        warehouse_id,
                        forecast["forecast_date"],
                        forecast["forecast_value"],
                        forecast["lower_bound"],
                        forecast["upper_bound"],
                    ),
                )
    return sum(len(forecasts) for _, _, _, forecasts in projections)


def detect_revenue_anomaly(connection: psycopg.Connection[Any]) -> bool:
    rows = connection.execute(
        """
        SELECT date_day, sum(revenue)::float
        FROM gold.fact_orders
        WHERE date_day < current_date
          AND status NOT IN ('cancelled', 'payment_failed')
        GROUP BY date_day
        ORDER BY date_day DESC
        LIMIT 15
        """
    ).fetchall()
    if len(rows) < 4:
        return False
    rows.reverse()
    history = [row[1] for row in rows[:-1]]
    actual = rows[-1][1]
    score = z_score_anomaly(history, actual)
    revenue_drop_ratio = float(os.getenv("REVENUE_DROP_RATIO", "0.75"))
    material_drop = actual < score["expected"] * revenue_drop_ratio
    if not score["is_anomaly"] and not material_drop:
        return False
    observed_at = datetime.combine(rows[-1][0], datetime.min.time(), timezone.utc)
    drivers = connection.execute(
        """
        SELECT orders.warehouse_id, products.category,
               sum(orders.revenue)::float AS revenue
        FROM gold.fact_orders AS orders
        LEFT JOIN gold.dim_product AS products USING (product_id)
        WHERE orders.date_day = %s
          AND orders.status NOT IN ('cancelled', 'payment_failed')
        GROUP BY orders.warehouse_id, products.category
        ORDER BY revenue
        LIMIT 5
        """,
        (rows[-1][0],),
    ).fetchall()
    driver_payload = [
        {"warehouse_id": row[0], "category": row[1], "revenue": row[2]} for row in drivers
    ]
    if actual < score["expected"]:
        action = "Review the lowest-revenue warehouse/category combinations and check inventory, pricing, and campaign changes."
    else:
        action = "Review the largest warehouse/category revenue contributors and confirm the increase is operationally sustainable."
    with connection.transaction():
        connection.execute(
            """
            INSERT INTO gold.anomalies
                (metric_name, observed_at, actual_value, expected_value, score, drivers, recommended_action)
            VALUES ('daily_revenue', %s, %s, %s, %s, %s, %s)
            ON CONFLICT (metric_name, observed_at) DO NOTHING
            """,
            (
                observed_at,
                actual,
                score["expected"],
                score["score"],
                Jsonb(driver_payload),
                action,
            ),
        )
    return True


def evaluate_alert_rules(
    connection: psycopg.Connection[Any], now: datetime | None = None
) -> int:
    """Evaluate four business rules and record idempotent alerts and Slack outcomes."""
    current_time = now or datetime.now(timezone.utc)
    webhook = os.getenv("SLACK_WEBHOOK_URL") or None
    delivery_threshold = float(os.getenv("DELIVERY_SLA_THRESHOLD", "0.15"))
    revenue_ratio = float(os.getenv("REVENUE_DROP_RATIO", "0.75"))
    payment_threshold = float(os.getenv("PAYMENT_FAILURE_THRESHOLD", "0.10"))
    created = 0

    inventory_rows = connection.execute(
        """
        SELECT inventory.warehouse_id, inventory.product_id, inventory.available_qty,
               inventory.reorder_level, coalesce(sum(forecast.forecast_value), 0)::float AS demand
        FROM gold.fact_inventory AS inventory
        LEFT JOIN gold.forecasts AS forecast
          ON forecast.target_metric = 'units'
         AND forecast.product_id = inventory.product_id
         AND forecast.warehouse_id = inventory.warehouse_id
         AND forecast.forecast_date BETWEEN current_date + 1 AND current_date + 7
        WHERE inventory.available_qty < inventory.reorder_level
        GROUP BY inventory.warehouse_id, inventory.product_id,
                 inventory.available_qty, inventory.reorder_level
        HAVING coalesce(sum(forecast.forecast_value), 0) > inventory.available_qty
        """
    ).fetchall()
    for row in inventory_rows:
        dedupe = f"inventory:{row[0]}:{row[1]}"
        created += _create_alert(
            connection,
            "inventory_forecast_risk",
            dedupe,
            "HIGH",
            "Inventory stockout risk",
            f"Product {row[1]} at {row[0]} has {row[2]} available units against forecast demand {row[4]:.1f}.",
            {"warehouse_id": row[0], "product_id": row[1], "available_qty": row[2], "forecast_demand": row[4]},
            webhook,
        )

    delivery = connection.execute(
        """
        SELECT count(*) FILTER (WHERE sla_breached)::float / nullif(count(*), 0)
        FROM gold.fact_delivery
        WHERE pickup_ts >= %s - interval '24 hours'
        """,
        (current_time,),
    ).fetchone()[0]
    if delivery is not None and delivery > delivery_threshold:
        created += _create_alert(
            connection,
            "delivery_sla_breach",
            f"delivery_sla:{current_time.date()}",
            "HIGH",
            "Delivery SLA breach threshold exceeded",
            f"The recent delivery breach rate is {delivery:.1%}, above the {delivery_threshold:.0%} threshold.",
            {"breach_rate": float(delivery), "threshold": delivery_threshold},
            webhook,
        )

    revenue = connection.execute(
        """
        WITH daily AS (
            SELECT date_day, sum(revenue)::float AS revenue
            FROM gold.fact_orders
            WHERE status NOT IN ('cancelled', 'payment_failed')
            GROUP BY date_day
        ), latest_day AS (
            SELECT max(date_day) AS date_day FROM daily
        )
        SELECT
            max(daily.revenue) FILTER (WHERE daily.date_day = latest_day.date_day),
            avg(daily.revenue) FILTER (
                WHERE daily.date_day BETWEEN latest_day.date_day - 7 AND latest_day.date_day - 1
            ),
            latest_day.date_day
        FROM daily CROSS JOIN latest_day
        GROUP BY latest_day.date_day
        """
    ).fetchone()
    if revenue is not None:
        actual_revenue, expected_revenue, revenue_date = revenue
        if expected_revenue and actual_revenue is not None and actual_revenue < expected_revenue * revenue_ratio:
            created += _create_alert(
                connection,
                "revenue_drop",
                f"revenue_drop:{revenue_date}",
                "HIGH",
                "Revenue materially below baseline",
                f"Revenue {actual_revenue:.2f} is below {revenue_ratio:.0%} of the recent daily baseline {expected_revenue:.2f}.",
                {"actual": float(actual_revenue), "expected": float(expected_revenue)},
                webhook,
            )

    payment = connection.execute(
        """
        SELECT count(*) FILTER (
                   WHERE event_type = 'payment.failed'
                      OR payload ->> 'payment_status' = 'failed'
               )::float / nullif(count(*), 0)
        FROM bronze.events
        WHERE event_type IN ('payment.succeeded', 'payment.failed')
          AND event_ts >= %s - interval '15 minutes'
        """,
        (current_time,),
    ).fetchone()[0]
    if payment is not None and payment > payment_threshold:
        created += _create_alert(
            connection,
            "payment_failure_rate",
            f"payment_failure:{current_time.strftime('%Y%m%d%H%M')}",
            "HIGH",
            "Payment failure rate elevated",
            f"Payment failures are {payment:.1%} of recent payment events, above the {payment_threshold:.0%} threshold.",
            {"failure_rate": float(payment), "threshold": payment_threshold},
            webhook,
        )
    return created
