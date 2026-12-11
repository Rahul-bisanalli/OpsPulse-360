"""Kafka-compatible producer and idempotent PostgreSQL-backed consumer."""

from __future__ import annotations

import argparse
import json
import os
import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import psycopg
from confluent_kafka import Consumer, KafkaError, Producer
from psycopg.types.json import Jsonb

TOPICS = ("orders.events", "payments.events", "delivery.events", "inventory.events")
EVENT_TYPE_TO_TOPIC = {
    "order.created": "orders.events",
    "payment.succeeded": "payments.events",
    "payment.failed": "payments.events",
    "delivery.updated": "delivery.events",
    "inventory.adjusted": "inventory.events",
}
LATE_AFTER = timedelta(minutes=15)


def topic_for(event_type: str) -> str:
    try:
        return EVENT_TYPE_TO_TOPIC[event_type]
    except KeyError as exc:
        raise ValueError(f"Unsupported event type: {event_type}") from exc


def kafka_client_config(brokers: str) -> dict[str, str]:
    config = {"bootstrap.servers": brokers}
    protocol = os.getenv("KAFKA_SECURITY_PROTOCOL")
    if protocol:
        config["security.protocol"] = protocol
    if protocol and protocol.startswith("SASL"):
        mechanism = os.getenv("KAFKA_SASL_MECHANISM")
        username = os.getenv("KAFKA_SASL_USERNAME")
        password = os.getenv("KAFKA_SASL_PASSWORD")
        if not mechanism or not username or not password:
            raise ValueError(
                "KAFKA_SASL_MECHANISM, KAFKA_SASL_USERNAME, and KAFKA_SASL_PASSWORD "
                "are required for SASL Kafka connections"
            )
        config.update(
            {
                "sasl.mechanism": mechanism,
                "sasl.username": username,
                "sasl.password": password,
            }
        )
    return config


def event_deltas(event: dict[str, Any]) -> dict[str, int | float]:
    """Map a supported event to counters for its event-time window."""
    event_type = event["event_type"]
    payload = event["payload"]
    if event_type == "order.created":
        return {"orders": 1, "revenue": float(payload.get("amount", 0))}
    if event_type in {"payment.succeeded", "payment.failed"}:
        failed = event_type == "payment.failed" or payload.get("payment_status") == "failed"
        return {"payments": 1, "payment_failures": int(failed), "payment_successes": int(not failed)}
    if event_type == "delivery.updated":
        late = payload.get("delivery_status") in {"delayed", "late"}
        return {"deliveries": 1, "delivery_late": int(late)}
    if event_type == "inventory.adjusted":
        return {"inventory_events": 1, "stockout_events": int(payload.get("available_qty", 1) <= 0)}
    raise ValueError(f"Unsupported event type: {event_type}")


def event_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def window_key(timestamp: datetime) -> tuple[str, datetime, datetime]:
    start = timestamp.replace(minute=(timestamp.minute // 15) * 15, second=0, microsecond=0)
    return f"live_summary::{start.isoformat()}", start, start + timedelta(minutes=15)


def validate_event(event: dict[str, Any]) -> None:
    required = {"event_id", "event_type", "event_ts", "schema_version", "source", "payload"}
    missing = required.difference(event)
    if missing:
        raise ValueError(f"Event envelope missing fields: {', '.join(sorted(missing))}")
    if not isinstance(event["payload"], dict):
        raise ValueError("Event payload must be a JSON object")
    topic_for(event["event_type"])
    event_timestamp(event["event_ts"])


def _send(producer: Producer, event: dict[str, Any], include_duplicate: bool = False) -> None:
    validate_event(event)
    topic = topic_for(event["event_type"])
    value = json.dumps(event, separators=(",", ":"), sort_keys=True).encode("utf-8")
    producer.produce(topic, key=event["event_id"], value=value)
    producer.poll(0)
    if include_duplicate:
        producer.produce(topic, key=event["event_id"], value=value)
        producer.poll(0)


def publish_file(events_path: Path, brokers: str, replay_as_live: bool = False) -> int:
    producer = Producer({**kafka_client_config(brokers), "enable.idempotence": True})
    sent = 0
    for line in events_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if replay_as_live:
            event["event_ts"] = datetime.now(timezone.utc).isoformat()
        _send(producer, event)
        sent += 1
    remaining = producer.flush(10)
    if remaining:
        raise TimeoutError(f"{remaining} Kafka messages were not delivered before timeout")
    return sent


def create_live_event(index: int, rng: random.Random) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    event_type = tuple(EVENT_TYPE_TO_TOPIC)[index % len(EVENT_TYPE_TO_TOPIC)]
    if event_type == "order.created":
        payload: dict[str, Any] = {"order_id": f"L{uuid.uuid4().hex[:12]}", "amount": round(rng.uniform(20, 250), 2)}
        if index > 0 and index % 20 == 0:
            payload["amount"] = round(payload["amount"] * 0.3, 2)
            payload["anomaly"] = "revenue_drop"
    elif event_type.startswith("payment."):
        event_type = "payment.failed" if index % 17 == 0 else "payment.succeeded"
        payload = {"payment_status": "failed" if event_type == "payment.failed" else "succeeded"}
    elif event_type == "delivery.updated":
        payload = {"delivery_status": "delayed" if index % 8 == 0 else "in_transit"}
    else:
        payload = {"product_id": f"P{index % 40 + 1:04d}", "warehouse_id": "W01", "available_qty": 0 if index % 23 == 0 else 15}
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "event_ts": now.isoformat(),
        "schema_version": 1,
        "source": "live-simulator",
        "payload": payload,
    }


def produce_live(brokers: str, interval_seconds: float, duplicate_rate: float) -> None:
    if interval_seconds <= 0:
        raise ValueError("interval-seconds must be greater than zero")
    if not 0 <= duplicate_rate <= 1:
        raise ValueError("duplicate-rate must be between 0 and 1")
    producer = Producer({**kafka_client_config(brokers), "enable.idempotence": True})
    rng = random.Random()
    index = 0
    try:
        while True:
            event = create_live_event(index, rng)
            _send(producer, event, include_duplicate=rng.random() < duplicate_rate)
            index += 1
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        pass
    finally:
        remaining = producer.flush(10)
        if remaining:
            raise TimeoutError(f"{remaining} Kafka messages were not delivered before timeout")


def _apply_event(connection: psycopg.Connection[Any], event: dict[str, Any], now: datetime) -> bool:
    validate_event(event)
    timestamp = event_timestamp(event["event_ts"])
    is_late = timestamp < now - LATE_AFTER
    with connection.transaction():
        inserted = connection.execute(
            """
            INSERT INTO bronze.events
                (event_id, event_type, event_ts, schema_version, source, payload, is_late)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
            """,
            (
                event["event_id"],
                event["event_type"],
                timestamp,
                event["schema_version"],
                event["source"],
                Jsonb(event["payload"]),
                is_late,
            ),
        ).fetchone()
        if inserted is None or is_late:
            return inserted is not None

        key, start, end = window_key(timestamp)
        connection.execute(
            """
            INSERT INTO bronze.live_metrics
                (metric_key, metric_value, window_started_at, window_ended_at)
            VALUES (%s, '{}'::jsonb, %s, %s)
            ON CONFLICT (metric_key) DO NOTHING
            """,
            (key, start, end),
        )
        current = connection.execute(
            "SELECT metric_value FROM bronze.live_metrics WHERE metric_key = %s FOR UPDATE",
            (key,),
        ).fetchone()[0]
        updated = dict(current)
        for name, value in event_deltas(event).items():
            updated[name] = updated.get(name, 0) + value
        connection.execute(
            """
            UPDATE bronze.live_metrics
            SET metric_value = %s, updated_at = now()
            WHERE metric_key = %s
            """,
            (Jsonb(updated), key),
        )
    return True


def consume(brokers: str, database_url: str, group_id: str) -> None:
    consumer = Consumer(
        {
            **kafka_client_config(brokers),
            "group.id": group_id,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    consumer.subscribe(list(TOPICS))
    try:
        with psycopg.connect(database_url) as connection:
            while True:
                message = consumer.poll(1.0)
                if message is None:
                    continue
                if message.error():
                    if message.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    raise RuntimeError(f"Kafka consumer error: {message.error()}")
                event = json.loads(message.value())
                _apply_event(connection, event, datetime.now(timezone.utc))
                # DB commit happens before Kafka offset commit; duplicate delivery is safe.
                consumer.commit(message=message, asynchronous=False)
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    publish_parser = subparsers.add_parser("publish-file")
    publish_parser.add_argument("--events", type=Path, default=Path("data/generated/events.jsonl"))
    publish_parser.add_argument("--brokers", default=os.getenv("REDPANDA_BROKERS", "localhost:19092"))
    publish_parser.add_argument("--replay-as-live", action="store_true")
    live_parser = subparsers.add_parser("produce-live")
    live_parser.add_argument("--brokers", default=os.getenv("REDPANDA_BROKERS", "localhost:19092"))
    live_parser.add_argument("--interval-seconds", type=float, default=1.0)
    live_parser.add_argument("--duplicate-rate", type=float, default=0.05)
    consumer_parser = subparsers.add_parser("consume")
    consumer_parser.add_argument("--brokers", default=os.getenv("REDPANDA_BROKERS", "localhost:19092"))
    consumer_parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    consumer_parser.add_argument("--group-id", default="opspulse-stream-processor")
    args = parser.parse_args(argv)
    if args.command == "publish-file":
        print(f"Published {publish_file(args.events, args.brokers, args.replay_as_live)} events")
    elif args.command == "produce-live":
        produce_live(args.brokers, args.interval_seconds, args.duplicate_rate)
    else:
        if not args.database_url:
            parser.error("Set DATABASE_URL or provide --database-url")
        consume(args.brokers, args.database_url, args.group_id)


if __name__ == "__main__":
    main()
