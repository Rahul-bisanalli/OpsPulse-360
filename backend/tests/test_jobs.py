from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from opspulse.jobs import run_job


def test_run_job_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL must be configured"):
        run_job("forecast", lambda _conn: 1)


def test_run_job_records_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/db")
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.execute.return_value.fetchone.return_value = (42,)

    with patch("opspulse.jobs.psycopg.connect", return_value=mock_conn):
        processed = run_job("forecast", lambda _conn: 7)

    assert processed == 7
    assert mock_conn.execute.call_count == 2
    assert "STATUS = 'SUCCESS'" in mock_conn.execute.call_args_list[1].args[0].upper()
    assert mock_conn.execute.call_args_list[1].args[1] == (7, 42)


def test_run_job_records_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost/db")
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.execute.return_value.fetchone.return_value = (99,)

    def failing_action(_conn: object) -> int:
        raise RuntimeError("boom")

    with patch("opspulse.jobs.psycopg.connect", return_value=mock_conn):
        with pytest.raises(RuntimeError, match="boom"):
            run_job("alerts", failing_action)

    assert mock_conn.execute.call_count == 2
    assert "STATUS = 'FAILED'" in mock_conn.execute.call_args_list[1].args[0].upper()
    assert mock_conn.execute.call_args_list[1].args[1] == ("boom", 99)
