"""Export immutable Bronze batches to local JSONL files or an S3 bucket."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row


def _write_batch(path: Path, rows: list[dict[str, Any]]) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(
        json.dumps(row, default=str, sort_keys=True, separators=(",", ":")) + "\n"
        for row in rows
    ).encode("utf-8")
    path.write_bytes(content)
    return content


def export_bronze(
    database_url: str,
    output_dir: Path,
    bucket: str | None = None,
    prefix: str = "opspulse/bronze",
) -> list[Path]:
    batches: dict[str, list[dict[str, Any]]] = defaultdict(list)
    cursors: dict[str, tuple[Any, str]] = {}
    with psycopg.connect(database_url, connect_timeout=3, row_factory=dict_row, autocommit=True) as connection:
        for source_name in ("orders", "customers", "products", "inventory", "delivery", "support", "marketing"):
            dataset = f"source_records:{source_name}"
            cursor = connection.execute(
                "SELECT cursor_ingested_at, cursor_id FROM bronze.archive_watermarks WHERE dataset_name = %s",
                (dataset,),
            ).fetchone()
            where = ""
            params: tuple[Any, ...] = (source_name,)
            if cursor:
                where = "AND (ingested_at, source_record_id) > (%s, %s)"
                params += (cursor["cursor_ingested_at"], cursor["cursor_id"])
            rows = connection.execute(
                f"""
                SELECT source_name, source_record_id, payload, ingested_at
                FROM bronze.source_records
                WHERE source_name = %s {where}
                ORDER BY ingested_at, source_record_id
                """,
                params,
            ).fetchall()
            for row in rows:
                ingestion_date = row["ingested_at"].date().isoformat()
                batches[
                    f"source_records/source_name={source_name}/ingestion_date={ingestion_date}"
                ].append(dict(row))
            if rows:
                last = rows[-1]
                cursors[dataset] = (last["ingested_at"], last["source_record_id"])

        for event_type in ("order.created", "payment.succeeded", "payment.failed", "delivery.updated", "inventory.adjusted"):
            dataset = f"events:{event_type}"
            cursor = connection.execute(
                "SELECT cursor_ingested_at, cursor_id FROM bronze.archive_watermarks WHERE dataset_name = %s",
                (dataset,),
            ).fetchone()
            where = ""
            params = (event_type,)
            if cursor:
                where = "AND (ingested_at, event_id) > (%s, %s)"
                params += (cursor["cursor_ingested_at"], cursor["cursor_id"])
            rows = connection.execute(
                f"""
                SELECT event_id, event_type, event_ts, schema_version, source, payload, ingested_at, is_late
                FROM bronze.events
                WHERE event_type = %s {where}
                ORDER BY ingested_at, event_id
                """,
                params,
            ).fetchall()
            for row in rows:
                ingestion_date = row["ingested_at"].date().isoformat()
                batches[
                    f"events/event_type={event_type}/ingestion_date={ingestion_date}"
                ].append(dict(row))
            if rows:
                last = rows[-1]
                cursors[dataset] = (last["ingested_at"], last["event_id"])

    paths: list[Path] = []
    s3_client = None
    if bucket:
        import boto3

        s3_client = boto3.client("s3")
    for partition, rows in batches.items():
        body = "".join(
            json.dumps(row, default=str, sort_keys=True, separators=(",", ":")) + "\n"
            for row in rows
        ).encode("utf-8")
        digest = hashlib.sha256(body).hexdigest()
        relative = Path(*partition.split("/")) / f"batch-{digest[:16]}.jsonl"
        destination = output_dir / relative
        _write_batch(destination, rows)
        paths.append(destination)
        if s3_client:
            key = f"{prefix.rstrip('/')}/{partition}/batch-{digest[:16]}.jsonl"
            s3_client.put_object(
                Bucket=bucket,
                Key=key,
                Body=body,
                ContentType="application/x-ndjson",
                Metadata={"sha256": digest, "record-count": str(len(rows))},
            )
    if cursors:
        with psycopg.connect(database_url, connect_timeout=3, autocommit=True) as connection:
            with connection.transaction():
                for dataset, (cursor_time, cursor_id) in cursors.items():
                    connection.execute(
                        """
                        INSERT INTO bronze.archive_watermarks
                            (dataset_name, cursor_ingested_at, cursor_id)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (dataset_name) DO UPDATE
                        SET cursor_ingested_at = EXCLUDED.cursor_ingested_at,
                            cursor_id = EXCLUDED.cursor_id,
                            updated_at = now()
                        WHERE (EXCLUDED.cursor_ingested_at, EXCLUDED.cursor_id)
                            > (bronze.archive_watermarks.cursor_ingested_at,
                               bronze.archive_watermarks.cursor_id)
                        """,
                        (dataset, cursor_time, cursor_id),
                    )
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/bronze"))
    parser.add_argument("--bucket", default=os.getenv("S3_BRONZE_BUCKET") or None)
    parser.add_argument("--prefix", default=os.getenv("S3_BRONZE_PREFIX", "opspulse/bronze"))
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set DATABASE_URL or provide --database-url")
    written = export_bronze(args.database_url, args.output_dir, args.bucket, args.prefix)
    print(f"Archived {len(written)} Bronze partitions to {args.output_dir}")


if __name__ == "__main__":
    main()
