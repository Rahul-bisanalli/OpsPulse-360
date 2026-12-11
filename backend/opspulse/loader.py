"""Load generated CSV source records into the append-only Bronze table."""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

IDENTITY_FIELDS = {
    "orders": ("order_id",),
    "customers": ("customer_id",),
    "products": ("product_id",),
    "inventory": ("warehouse_id", "product_id"),
    "delivery": ("order_id",),
    "support": ("ticket_id",),
    "marketing": ("campaign_id", "date"),
}


def load_generated_files(input_dir: Path, database_url: str) -> int:
    """Insert source rows by natural key; repeat loads do not duplicate Bronze data."""
    inserted = 0
    with psycopg.connect(database_url) as connection:
        for source_name, identity_fields in IDENTITY_FIELDS.items():
            path = input_dir / f"{source_name}.csv"
            if not path.is_file():
                raise FileNotFoundError(f"Required generated source file not found: {path}")
            with path.open(newline="", encoding="utf-8") as file:
                for row in csv.DictReader(file):
                    source_record_id = ":".join(row[field] for field in identity_fields)
                    result = connection.execute(
                        """
                        INSERT INTO bronze.source_records (source_name, source_record_id, payload)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (source_name, source_record_id) DO NOTHING
                        """,
                        (source_name, source_record_id, Jsonb(row)),
                    )
                    inserted += result.rowcount
    return inserted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/generated"))
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set DATABASE_URL or provide --database-url")
    inserted = load_generated_files(args.input_dir, args.database_url)
    print(f"Inserted {inserted} new source records from {args.input_dir}")


if __name__ == "__main__":
    main()
