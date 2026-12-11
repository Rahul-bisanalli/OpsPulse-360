from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

from opspulse.jobs import run_job


class JobsTests(unittest.TestCase):
    def test_run_job_requires_database_url(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "DATABASE_URL must be configured"):
                run_job("forecast", lambda _conn: 1)

    def test_run_job_records_success(self) -> None:
        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchone.return_value = (42,)

        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:pass@localhost/db"}),
            patch("opspulse.jobs.psycopg.connect", return_value=mock_conn),
        ):
            processed = run_job("forecast", lambda _conn: 7)

        self.assertEqual(processed, 7)
        self.assertEqual(mock_conn.execute.call_count, 2)
        self.assertIn("STATUS = 'SUCCESS'", mock_conn.execute.call_args_list[1].args[0].upper())
        self.assertEqual(mock_conn.execute.call_args_list[1].args[1], (7, 42))

    def test_run_job_records_failure(self) -> None:
        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchone.return_value = (99,)

        def failing_action(_conn: object) -> int:
            raise RuntimeError("boom")

        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:pass@localhost/db"}),
            patch("opspulse.jobs.psycopg.connect", return_value=mock_conn),
        ):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                run_job("alerts", failing_action)

        self.assertEqual(mock_conn.execute.call_count, 2)
        self.assertIn("STATUS = 'FAILED'", mock_conn.execute.call_args_list[1].args[0].upper())
        self.assertEqual(mock_conn.execute.call_args_list[1].args[1], ("boom", 99))
