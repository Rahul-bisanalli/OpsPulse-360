"""Deterministic synthetic datasets and streaming events for OpsPulse 360."""

from __future__ import annotations

import argparse
import csv
import json
import random
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

NAMESPACE = uuid.UUID("860c4218-31af-4240-95dc-3e6ab5207ca0")


def _iso(value: date | datetime) -> str:
    return value.isoformat()


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def generate(seed: int = 360, as_of: date = date(2026, 12, 1)) -> dict[str, list[dict[str, Any]]]:
    """Create related source datasets and event fixtures using only the standard library."""
    rng = random.Random(seed)
    customers = [
        {
            "customer_id": f"C{i:05d}",
            "city": rng.choice(["Austin", "Chicago", "Denver", "Atlanta", "Seattle"]),
            "state": rng.choice(["TX", "IL", "CO", "GA", "WA"]),
            "segment": rng.choice(["Consumer", "Business", "Premium"]),
            "registration_date": _iso(as_of - timedelta(days=rng.randint(30, 1200))),
        }
        for i in range(1, 201)
    ]
    products = [
        {
            "product_id": f"P{i:04d}",
            "category": rng.choice(["Home", "Electronics", "Apparel", "Beauty", "Sports"]),
            "brand": f"Brand-{(i % 12) + 1:02d}",
            "cost": round(rng.uniform(5, 180), 2),
            "selling_price": round(rng.uniform(15, 300), 2),
            "supplier_id": f"S{(i % 20) + 1:03d}",
        }
        for i in range(1, 41)
    ]
    warehouses = [f"W{i:02d}" for i in range(1, 6)]

    orders: list[dict[str, Any]] = []
    for i in range(1, 1001):
        order_date = as_of if i > 985 else as_of - timedelta(days=rng.randint(1, 89))
        product = products[rng.randrange(len(products))]
        status = rng.choices(
            ["delivered", "shipped", "pending", "cancelled", "payment_failed"],
            weights=[58, 18, 12, 7, 5],
        )[0]
        if i % 137 == 0:
            status = "payment_failed"
        unit_count = rng.randint(1, 4)
        amount = float(product["selling_price"]) * unit_count
        if order_date == as_of:
            amount *= 0.25
        orders.append(
            {
                "order_id": f"O{i:07d}",
                "customer_id": rng.choice(customers)["customer_id"],
                "product_id": product["product_id"],
                "warehouse_id": rng.choice(warehouses),
                "timestamp": _iso(
                    datetime.combine(order_date, time(rng.randrange(24), rng.randrange(60)), timezone.utc)
                ),
                "quantity": unit_count,
                "amount": round(amount, 2),
                "status": status,
            }
        )

    inventory = []
    for warehouse_id in warehouses:
        for product in products:
            reorder_level = rng.randint(8, 30)
            available_qty = rng.randint(0, 160)
            inventory.append(
                {
                    "warehouse_id": warehouse_id,
                    "product_id": product["product_id"],
                    "available_qty": available_qty,
                    "reserved_qty": rng.randint(0, 15),
                    "reorder_level": reorder_level,
                    "updated_at": _iso(datetime.combine(as_of, time(12), timezone.utc)),
                }
            )
    for row in inventory[:4]:
        row["available_qty"] = 0

    delivery = []
    for order in orders:
        if order["status"] in {"cancelled", "payment_failed", "pending"}:
            continue
        order_time = datetime.fromisoformat(order["timestamp"])
        expected = order_time + timedelta(days=3)
        recent_order = order_time.date() == as_of
        late = (
            (rng.random() < 0.72 if recent_order else rng.random() < 0.13)
            or int(order["order_id"][1:]) % 53 == 0
        )
        actual = expected + timedelta(hours=rng.randint(5, 40)) if late else expected - timedelta(hours=2)
        delivery.append(
            {
                "order_id": order["order_id"],
                "partner": rng.choice(["ParcelPro", "SwiftShip", "Northstar"]),
                "pickup_time": _iso(order_time + timedelta(hours=5)),
                "expected_delivery": _iso(expected),
                "actual_delivery": _iso(actual),
                "status": "delayed" if late else "delivered",
            }
        )

    support = []
    for i, order in enumerate(rng.sample(orders, 180), start=1):
        created = datetime.fromisoformat(order["timestamp"]) + timedelta(days=1)
        support.append(
            {
                "ticket_id": f"T{i:06d}",
                "customer_id": order["customer_id"],
                "order_id": order["order_id"],
                "issue_type": rng.choice(["delivery", "refund", "product", "payment"]),
                "priority": rng.choice(["low", "medium", "high"]),
                "created_at": _iso(created),
                "resolved_at": _iso(created + timedelta(hours=rng.randint(1, 72)))
                if rng.random() > 0.12
                else "",
            }
        )

    marketing = []
    for day_offset in range(30):
        day = as_of - timedelta(days=29 - day_offset)
        for campaign in range(1, 5):
            impressions = rng.randint(4000, 30000)
            clicks = rng.randint(100, max(101, impressions // 8))
            conversions = rng.randint(1, max(2, clicks // 5))
            spend = round(rng.uniform(150, 1500), 2)
            if day_offset == 27 and campaign == 2:
                conversions = max(0, conversions // 5)
            marketing.append(
                {
                    "campaign_id": f"M{campaign:03d}",
                    "date": _iso(day),
                    "channel": ["Search", "Social", "Email", "Affiliate"][campaign - 1],
                    "spend": spend,
                    "impressions": impressions,
                    "clicks": clicks,
                    "conversions": conversions,
                }
            )

    events: list[dict[str, Any]] = []
    selected_orders = orders[-120:]
    for i, order in enumerate(selected_orders):
        kind = ["order.created", "payment.succeeded", "delivery.updated", "inventory.adjusted"][i % 4]
        payload: dict[str, Any] = {"order_id": order["order_id"], "status": order["status"]}
        if kind == "order.created":
            payload.update({"amount": order["amount"], "warehouse_id": order["warehouse_id"]})
        elif kind == "payment.succeeded":
            payload["payment_status"] = "failed" if order["status"] == "payment_failed" else "succeeded"
        elif kind == "delivery.updated":
            payload["delivery_status"] = "delayed" if i % 7 == 0 else "in_transit"
        else:
            row = inventory[i % len(inventory)]
            payload.update(
                {
                    "product_id": row["product_id"],
                    "warehouse_id": row["warehouse_id"],
                    "available_qty": row["available_qty"],
                }
            )
        event_time = datetime.fromisoformat(order["timestamp"])
        # A controlled recent revenue dip plus out-of-order event-time fixtures.
        if i >= 108 and kind == "order.created":
            payload["amount"] = round(float(payload.get("amount", 0)) * 0.35, 2)
            payload["anomaly"] = "revenue_drop"
        if i in {31, 74, 113}:
            event_time -= timedelta(hours=9)
        event_id = str(uuid.uuid5(NAMESPACE, f"{seed}:{i}:{kind}"))
        events.append(
            {
                "event_id": event_id,
                "event_type": kind,
                "event_ts": _iso(event_time),
                "schema_version": 1,
                "source": "synthetic-generator",
                "payload": payload,
            }
        )
    for index in (12, 63):
        duplicate = dict(events[index])
        duplicate["delivery_attempt"] = 2
        events.append(duplicate)

    return {
        "customers": customers,
        "products": products,
        "orders": orders,
        "inventory": inventory,
        "delivery": delivery,
        "support": support,
        "marketing": marketing,
        "events": events,
    }


FIELDS = {
    "orders": ["order_id", "customer_id", "product_id", "warehouse_id", "timestamp", "quantity", "amount", "status"],
    "customers": ["customer_id", "city", "state", "segment", "registration_date"],
    "products": ["product_id", "category", "brand", "cost", "selling_price", "supplier_id"],
    "inventory": ["warehouse_id", "product_id", "available_qty", "reserved_qty", "reorder_level", "updated_at"],
    "delivery": ["order_id", "partner", "pickup_time", "expected_delivery", "actual_delivery", "status"],
    "support": ["ticket_id", "customer_id", "order_id", "issue_type", "priority", "created_at", "resolved_at"],
    "marketing": ["campaign_id", "date", "channel", "spend", "impressions", "clicks", "conversions"],
}


def write_dataset(output_dir: Path, datasets: dict[str, list[dict[str, Any]]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, fields in FIELDS.items():
        _write_csv(output_dir / f"{name}.csv", datasets[name], fields)
    with (output_dir / "events.jsonl").open("w", encoding="utf-8") as file:
        for event in datasets["events"]:
            file.write(json.dumps(event, separators=(",", ":"), sort_keys=True) + "\n")


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("data/generated"))
    parser.add_argument("--seed", type=int, default=360)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 1))
    args = parser.parse_args(argv)
    datasets = generate(seed=args.seed, as_of=args.as_of)
    write_dataset(args.out_dir, datasets)
    counts = ", ".join(f"{name}={len(rows)}" for name, rows in datasets.items())
    print(f"Wrote {counts} to {args.out_dir}")


if __name__ == "__main__":
    main()
