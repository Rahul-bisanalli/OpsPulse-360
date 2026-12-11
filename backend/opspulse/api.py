"""FastAPI application for analytics, monitoring, and alert workflows."""

from __future__ import annotations

import hmac
import os
from collections.abc import Callable
from datetime import date
from typing import Any

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from psycopg.rows import dict_row

from opspulse.auth import decode_token, issue_token

app = FastAPI(title="OpsPulse 360 API", version="0.1.0")
allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)
bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str
    password: str


class AlertStatusUpdate(BaseModel):
    status: str = Field(pattern="^(ACKNOWLEDGED|RESOLVED)$")


def _database_url() -> str:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    return value


def _query(sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    try:
        with psycopg.connect(_database_url(), connect_timeout=3, row_factory=dict_row) as connection:
            return list(connection.execute(sql, parameters).fetchall())
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Analytics data is temporarily unavailable") from exc


def _require_roles(*roles: str) -> Callable[..., dict[str, Any]]:
    def dependency(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> dict[str, Any]:
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer token required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        secret = os.getenv("JWT_SECRET", "")
        if not secret:
            raise HTTPException(status_code=503, detail="JWT_SECRET is not configured")
        try:
            claims = decode_token(credentials.credentials, secret)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        if roles and claims["role"] not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return claims

    return dependency


def _paged(sql: str, count_sql: str, parameters: tuple[Any, ...], limit: int, offset: int) -> dict[str, Any]:
    rows = _query(sql, parameters + (limit, offset))
    count = _query(count_sql, parameters)[0]["total"]
    return {"items": rows, "total": count, "limit": limit, "offset": offset}


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/auth/login", tags=["auth"])
def login(request: LoginRequest) -> dict[str, str]:
    secret = os.getenv("JWT_SECRET", "")
    if not secret:
        raise HTTPException(status_code=503, detail="JWT_SECRET is not configured")
    users = {
        "executive": ("executive", os.getenv("DEMO_EXECUTIVE_PASSWORD", "")),
        "operations": ("operations", os.getenv("DEMO_OPERATIONS_PASSWORD", "")),
    }
    user = users.get(request.username)
    if not user or not user[1] or not hmac.compare_digest(request.password, user[1]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"access_token": issue_token(request.username, user[0], secret), "token_type": "bearer"}


@app.get("/api/v1/dashboard/kpis", tags=["analytics"])
def dashboard_kpis(
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    rows = _query(
        """
        SELECT
          coalesce((SELECT sum(revenue) FROM gold.fact_orders
                    WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')), 0) AS revenue_today,
          coalesce((SELECT count(*) FROM gold.fact_orders
                    WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')), 0) AS orders_today,
          coalesce((SELECT sum(units) FROM gold.fact_orders
                    WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')), 0) AS units_today,
          coalesce((SELECT sum(margin) FROM gold.fact_orders
                    WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')), 0) AS margin_today,
          coalesce((SELECT avg(revenue) FROM gold.fact_orders
                    WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')), 0) AS aov_today,
          coalesce((
            SELECT (today.revenue - prior.revenue) / nullif(prior.revenue, 0)
            FROM (SELECT sum(revenue) AS revenue FROM gold.fact_orders
                  WHERE date_day = current_date AND status NOT IN ('cancelled', 'payment_failed')) today
            CROSS JOIN (SELECT sum(revenue) AS revenue FROM gold.fact_orders
                        WHERE date_day = current_date - 1 AND status NOT IN ('cancelled', 'payment_failed')) prior
          ), 0) AS revenue_growth_vs_yesterday,
          coalesce((SELECT count(*) FROM gold.dim_customer
                    WHERE registration_date = current_date), 0) AS new_customers_today,
          coalesce((SELECT count(*) FROM gold.fact_inventory
                    WHERE available_qty < reorder_level), 0) AS inventory_risk_items,
          coalesce((SELECT avg(days_of_inventory) FROM gold.fact_inventory), 0) AS average_days_of_inventory,
          coalesce((SELECT count(*) FROM gold.fact_delivery
                    WHERE sla_breached), 0) AS delivery_breaches,
          coalesce((SELECT count(*) FROM gold.alerts WHERE status = 'OPEN'), 0) AS open_alerts,
          coalesce((SELECT count(*) FILTER (WHERE NOT sla_breached)::numeric
                    / nullif(count(*), 0) FROM gold.fact_delivery), 0) AS delivery_on_time_rate,
          coalesce((
            SELECT count(*)::numeric / nullif((SELECT count(*) FROM gold.dim_customer), 0)
            FROM (
              SELECT customer_id FROM gold.fact_orders
              WHERE status NOT IN ('cancelled', 'payment_failed')
              GROUP BY customer_id HAVING count(*) > 1
            ) repeat_customers
          ), 0) AS repeat_customer_ratio,
          coalesce((SELECT sum(clicks)::numeric / nullif(sum(impressions), 0)
                    FROM gold.mart_marketing_performance), 0) AS marketing_ctr,
          coalesce((SELECT sum(conversions)::numeric / nullif(sum(clicks), 0)
                    FROM gold.mart_marketing_performance), 0) AS marketing_conversion_rate,
          coalesce((SELECT sum(spend) / nullif(sum(conversions), 0)
                    FROM gold.mart_marketing_performance), 0) AS marketing_cac,
          coalesce((SELECT sum(estimated_attributed_revenue) / nullif(sum(spend), 0)
                    FROM gold.mart_marketing_performance), 0) AS marketing_roas,
          coalesce(((SELECT sum(estimated_attributed_revenue) - sum(spend)
                     FROM gold.mart_marketing_performance)
                    / nullif((SELECT sum(spend) FROM gold.mart_marketing_performance), 0)), 0) AS marketing_roi
        """
    )
    return rows[0]


@app.get("/api/v1/live", tags=["monitoring"])
def live_metrics(
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    metrics = _query(
        """
        SELECT metric_key, metric_value, window_started_at, window_ended_at, updated_at
        FROM bronze.live_metrics
        WHERE window_ended_at > now() - interval '15 minutes'
        ORDER BY window_started_at DESC
        """
    )
    return {"metrics": metrics}


@app.get("/api/v1/revenue", tags=["analytics"])
def revenue(
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(30, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    conditions = ["1 = 1"]
    params: list[Any] = []
    if start_date:
        conditions.append("date_day >= %s")
        params.append(start_date)
    if end_date:
        conditions.append("date_day <= %s")
        params.append(end_date)
    where = " AND ".join(conditions)
    return _paged(
        f"SELECT date_day, sum(revenue) AS revenue, count(*) AS orders, sum(units) AS units, sum(margin) AS margin "
        f"FROM gold.fact_orders WHERE {where} GROUP BY date_day ORDER BY date_day DESC LIMIT %s OFFSET %s",
        f"SELECT count(*) AS total FROM (SELECT date_day FROM gold.fact_orders WHERE {where} GROUP BY date_day) days",
        tuple(params),
        limit,
        offset,
    )


@app.get("/api/v1/orders", tags=["orders"])
def orders(
    status_filter: str | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    where = "WHERE status = %s" if status_filter else ""
    params = (status_filter,) if status_filter else ()
    return _paged(
        f"SELECT * FROM gold.fact_orders {where} ORDER BY order_ts DESC LIMIT %s OFFSET %s",
        f"SELECT count(*) AS total FROM gold.fact_orders {where}",
        params,
        limit,
        offset,
    )


@app.get("/api/v1/inventory", tags=["inventory"])
def inventory(
    at_risk: bool = False,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    where = "WHERE available_qty < reorder_level" if at_risk else ""
    return _paged(
        f"SELECT * FROM gold.fact_inventory {where} ORDER BY available_qty ASC LIMIT %s OFFSET %s",
        f"SELECT count(*) AS total FROM gold.fact_inventory {where}",
        (),
        limit,
        offset,
    )


@app.get("/api/v1/customers", tags=["customers"])
def customers(
    segment: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    where = "WHERE segment = %s" if segment else ""
    params = (segment,) if segment else ()
    return _paged(
        f"""
        SELECT customers.*, coalesce(order_stats.order_count, 0) AS order_count,
               coalesce(order_stats.lifetime_revenue, 0) AS lifetime_revenue,
               coalesce(order_stats.order_count > 1, false) AS is_repeat_customer
        FROM gold.dim_customer AS customers
        LEFT JOIN (
            SELECT customer_id, count(*) AS order_count, sum(revenue) AS lifetime_revenue
            FROM gold.fact_orders
            WHERE status NOT IN ('cancelled', 'payment_failed')
            GROUP BY customer_id
        ) AS order_stats USING (customer_id)
        {where} ORDER BY customer_id LIMIT %s OFFSET %s
        """,
        f"SELECT count(*) AS total FROM gold.dim_customer {where}",
        params,
        limit,
        offset,
    )


@app.get("/api/v1/delivery", tags=["delivery"])
def deliveries(
    partner: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    where = "WHERE partner = %s" if partner else ""
    params = (partner,) if partner else ()
    return _paged(
        f"SELECT * FROM gold.fact_delivery {where} ORDER BY pickup_ts DESC LIMIT %s OFFSET %s",
        f"SELECT count(*) AS total FROM gold.fact_delivery {where}",
        params,
        limit,
        offset,
    )


@app.get("/api/v1/marketing", tags=["analytics"])
def marketing(
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    conditions = ["1 = 1"]
    params: list[Any] = []
    if start_date:
        conditions.append("campaign_date >= %s")
        params.append(start_date)
    if end_date:
        conditions.append("campaign_date <= %s")
        params.append(end_date)
    where = " AND ".join(conditions)
    return _paged(
        f"SELECT * FROM gold.mart_marketing_performance WHERE {where} "
        "ORDER BY campaign_date DESC, campaign_id LIMIT %s OFFSET %s",
        f"SELECT count(*) AS total FROM gold.mart_marketing_performance WHERE {where}",
        tuple(params),
        limit,
        offset,
    )


@app.get("/api/v1/forecasts", tags=["intelligence"])
def forecasts(
    metric: str = Query("revenue", pattern="^(revenue|units)$"),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    return {"items": _query(
        """
        SELECT forecast_date, target_metric, forecast_value, lower_bound, upper_bound, generated_at
        FROM gold.forecasts
        WHERE target_metric = %s AND product_id = '*' AND warehouse_id = '*'
        ORDER BY forecast_date
        """,
        (metric,),
    )}


@app.get("/api/v1/anomalies", tags=["intelligence"])
def anomalies(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    return _paged(
        "SELECT * FROM gold.anomalies ORDER BY observed_at DESC LIMIT %s OFFSET %s",
        "SELECT count(*) AS total FROM gold.anomalies",
        (),
        limit,
        offset,
    )


@app.get("/api/v1/alerts", tags=["alerts"])
def alerts(
    status_filter: str | None = Query(None, alias="status"),
    severity: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    if status_filter and status_filter not in {"OPEN", "ACKNOWLEDGED", "RESOLVED"}:
        raise HTTPException(status_code=422, detail="Unsupported alert status")
    if severity and severity not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        raise HTTPException(status_code=422, detail="Unsupported alert severity")
    filters = []
    params: list[Any] = []
    if status_filter:
        filters.append("alerts.status = %s")
        params.append(status_filter)
    if severity:
        filters.append("alerts.severity = %s")
        params.append(severity)
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    return _paged(
        f"""
        SELECT alerts.*,
               coalesce((
                 SELECT jsonb_agg(jsonb_build_object(
                   'channel', logs.channel,
                   'attempted_at', logs.attempted_at,
                   'outcome', logs.outcome,
                   'response_detail', logs.response_detail
                 ) ORDER BY logs.attempted_at DESC)
                 FROM bronze.notification_logs AS logs
                 WHERE logs.alert_id = alerts.alert_id
               ), '[]'::jsonb) AS notification_logs
        FROM gold.alerts AS alerts {where}
        ORDER BY alerts.created_at DESC LIMIT %s OFFSET %s
        """,
        f"SELECT count(*) AS total FROM gold.alerts AS alerts {where}",
        tuple(params),
        limit,
        offset,
    )


@app.patch("/api/v1/alerts/{alert_id}", tags=["alerts"])
def update_alert(
    alert_id: int,
    request: AlertStatusUpdate,
    _user: dict[str, Any] = Depends(_require_roles("operations")),
) -> dict[str, Any]:
    timestamp_column = "acknowledged_at" if request.status == "ACKNOWLEDGED" else "resolved_at"
    allowed_previous_states = ("OPEN",) if request.status == "ACKNOWLEDGED" else ("OPEN", "ACKNOWLEDGED")
    state_placeholders = ", ".join("%s" for _ in allowed_previous_states)
    rows = _query(
        f"""
        UPDATE gold.alerts
        SET status = %s, {timestamp_column} = now()
        WHERE alert_id = %s AND status IN ({state_placeholders})
        RETURNING alert_id, status, acknowledged_at, resolved_at
        """,
        (request.status, alert_id, *allowed_previous_states),
    )
    if not rows:
        existing = _query("SELECT status FROM gold.alerts WHERE alert_id = %s", (alert_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Alert not found")
        raise HTTPException(status_code=409, detail=f"Alert cannot transition from {existing[0]['status']}")
    return rows[0]


@app.get("/api/v1/pipeline/health", tags=["pipeline"])
def pipeline_health(
    _user: dict[str, Any] = Depends(_require_roles("executive", "operations")),
) -> dict[str, Any]:
    runs = _query(
        """
        SELECT run_id, pipeline_name, status, started_at, finished_at, records_processed, error_message
        FROM bronze.pipeline_runs
        ORDER BY started_at DESC LIMIT 50
        """
    )
    events = _query(
        """
        SELECT count(*) AS events_last_hour,
               max(ingested_at) AS latest_event_ingested_at,
               count(*) FILTER (WHERE is_late) AS late_event_count
        FROM bronze.events
        WHERE ingested_at >= now() - interval '1 hour'
        """
    )
    return {"runs": runs, "stream": events[0]}
