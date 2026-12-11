import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from opspulse.generator import FIELDS, generate, write_dataset


class GeneratorTests(unittest.TestCase):
    def test_seed_is_reproducible_and_contains_required_domains(self):
        first = generate(seed=19, as_of=date(2026, 12, 1))
        second = generate(seed=19, as_of=date(2026, 12, 1))
        self.assertEqual(first, second)
        self.assertEqual(set(FIELDS), {"orders", "customers", "products", "inventory", "delivery", "support", "marketing"})
        for dataset, required_fields in FIELDS.items():
            self.assertTrue(required_fields)
            self.assertGreater(len(first[dataset]), 0)

    def test_stream_fixture_includes_duplicate_ids_and_anomalies(self):
        events = generate()["events"]
        event_ids = [event["event_id"] for event in events]
        self.assertLess(len(set(event_ids)), len(event_ids))
        self.assertTrue(any(event["payload"].get("anomaly") == "revenue_drop" for event in events))

    def test_seed_contains_stockout_payment_sla_and_revenue_scenarios(self):
        data = generate()
        self.assertTrue(any(row["available_qty"] == 0 for row in data["inventory"]))
        self.assertTrue(any(row["status"] == "payment_failed" for row in data["orders"]))
        self.assertTrue(any(row["status"] == "delayed" for row in data["delivery"]))
        daily_revenue = {}
        for order in data["orders"]:
            if order["status"] in {"cancelled", "payment_failed"}:
                continue
            day = order["timestamp"][:10]
            daily_revenue[day] = daily_revenue.get(day, 0) + order["amount"]
        sorted_days = sorted(daily_revenue)
        newest_day = sorted_days[-1]
        prior_days = [daily_revenue[day] for day in sorted_days[-8:-1]]
        self.assertLess(daily_revenue[newest_day], sum(prior_days) / len(prior_days) * 0.75)

    def test_write_dataset_outputs_contract_columns_and_jsonl(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            write_dataset(output, generate())
            for name, fields in FIELDS.items():
                with (output / f"{name}.csv").open(newline="", encoding="utf-8") as file:
                    reader = csv.DictReader(file)
                    self.assertEqual(reader.fieldnames, fields)
                    self.assertGreater(len(list(reader)), 0)
            with (output / "events.jsonl").open(encoding="utf-8") as file:
                self.assertGreater(len([json.loads(line) for line in file]), 0)


if __name__ == "__main__":
    unittest.main()
