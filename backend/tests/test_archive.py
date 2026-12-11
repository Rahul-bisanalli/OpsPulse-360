import json
import tempfile
import unittest
from pathlib import Path

from opspulse.archive import _write_batch


class ArchiveTests(unittest.TestCase):
    def test_batch_is_json_lines_and_deterministic_for_same_records(self):
        rows = [{"source_name": "orders", "source_record_id": "O1", "payload": {"amount": 9}}]
        with tempfile.TemporaryDirectory() as temp_dir:
            first = Path(temp_dir) / "first.jsonl"
            second = Path(temp_dir) / "second.jsonl"
            first_bytes = _write_batch(first, rows)
            second_bytes = _write_batch(second, rows)
            self.assertEqual(first_bytes, second_bytes)
            self.assertEqual(json.loads(first.read_text(encoding="utf-8")), rows[0])


if __name__ == "__main__":
    unittest.main()
