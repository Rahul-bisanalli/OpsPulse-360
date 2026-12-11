from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from opspulse.loader import IDENTITY_FIELDS, load_generated_files


def _write_minimal_csvs(directory: Path) -> None:
    headers = {
        "orders": "order_id,customer_id,product_id,warehouse_id,timestamp,quantity,amount,status",
        "customers": "customer_id,city,state,segment,registration_date",
        "products": "product_id,category,brand,cost,selling_price,supplier_id",
        "inventory": "warehouse_id,product_id,available_qty,reserved_qty,reorder_level,updated_at",
        "delivery": "order_id,partner,pickup_time,expected_delivery,actual_delivery,status",
        "support": "ticket_id,customer_id,order_id,issue_type,priority,created_at,resolved_at",
        "marketing": "campaign_id,date,channel,spend,impressions,clicks,conversions",
    }
    rows = {
        "orders": "ORD-1,CUST-1,PROD-1,WH-1,2026-12-01T10:00:00Z,1,100.0,COMPLETED",
        "customers": "CUST-1,Bengaluru,KA,Enterprise,2026-01-01",
        "products": "PROD-1,Electronics,Acme,50.0,100.0,SUP-1",
        "inventory": "WH-1,PROD-1,20,5,10,2026-12-01T10:00:00Z",
        "delivery": "ORD-1,FastShip,2026-12-01T11:00:00Z,2026-12-02T11:00:00Z,2026-12-02T10:00:00Z,DELIVERED",
        "support": "TKT-1,CUST-1,ORD-1,Delay,HIGH,2026-12-01T12:00:00Z,",
        "marketing": "CMP-1,2026-12-01,Search,500.0,1000,100,10",
    }
    for name, header in headers.items():
        (directory / f"{name}.csv").write_text(f"{header}\n{rows[name]}\n", encoding="utf-8")


class LoaderTests(unittest.TestCase):
    def test_load_generated_files_missing_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("opspulse.loader.psycopg.connect"):
                with self.assertRaisesRegex(FileNotFoundError, "orders.csv"):
                    load_generated_files(Path(tmp), "postgresql://user:pass@localhost/db")

    def test_load_generated_files_inserts_all_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            _write_minimal_csvs(tmp_path)
            mock_conn = MagicMock()
            mock_conn.__enter__.return_value = mock_conn
            mock_conn.execute.return_value.rowcount = 1

            with patch("opspulse.loader.psycopg.connect", return_value=mock_conn):
                inserted = load_generated_files(tmp_path, "postgresql://user:pass@localhost/db")

            self.assertEqual(inserted, len(IDENTITY_FIELDS))
            recorded_ids = {call.args[1][0]: call.args[1][1] for call in mock_conn.execute.call_args_list}
            self.assertEqual(recorded_ids["orders"], "ORD-1")
            self.assertEqual(recorded_ids["inventory"], "WH-1:PROD-1")
            self.assertEqual(recorded_ids["marketing"], "CMP-1:2026-12-01")
