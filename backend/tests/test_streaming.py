import unittest
from datetime import datetime, timezone
import random
from unittest.mock import patch

from opspulse.streaming import (
    event_deltas,
    event_timestamp,
    kafka_client_config,
    topic_for,
    validate_event,
    window_key,
)


class StreamingTests(unittest.TestCase):
    def test_domain_topics_and_event_counters(self):
        self.assertEqual(topic_for("payment.failed"), "payments.events")
        self.assertEqual(
            event_deltas(
                {"event_type": "payment.failed", "payload": {"payment_status": "failed"}}
            ),
            {"payments": 1, "payment_failures": 1, "payment_successes": 0},
        )
        self.assertEqual(
            event_deltas(
                {"event_type": "order.created", "payload": {"amount": 12.5}}
            ),
            {"orders": 1, "revenue": 12.5},
        )

    def test_event_envelope_validation_rejects_missing_fields(self):
        with self.assertRaisesRegex(ValueError, "missing fields"):
            validate_event({"event_id": "only-id"})

    def test_event_time_window_is_fifteen_minutes_and_utc_aware(self):
        timestamp = event_timestamp("2026-12-01T10:29:30+00:00")
        key, start, end = window_key(timestamp)
        self.assertIn("10:15:00", key)
        self.assertEqual(start, datetime(2026, 12, 1, 10, 15, tzinfo=timezone.utc))
        self.assertEqual(end - start, __import__("datetime").timedelta(minutes=15))

    def test_sasl_configuration_requires_and_maps_credentials(self):
        with patch.dict(
            "os.environ",
            {
                "KAFKA_SECURITY_PROTOCOL": "SASL_SSL",
                "KAFKA_SASL_MECHANISM": "SCRAM-SHA-512",
                "KAFKA_SASL_USERNAME": "demo-user",
                "KAFKA_SASL_PASSWORD": "demo-password",
            },
        ):
            config = kafka_client_config("broker:9094")
        self.assertEqual(config["security.protocol"], "SASL_SSL")
        self.assertEqual(config["sasl.mechanism"], "SCRAM-SHA-512")
        self.assertEqual(config["sasl.username"], "demo-user")
        self.assertEqual(config["sasl.password"], "demo-password")

    def test_sasl_configuration_fails_explicitly_when_credentials_missing(self):
        with patch.dict("os.environ", {"KAFKA_SECURITY_PROTOCOL": "SASL_SSL"}, clear=True):
            with self.assertRaisesRegex(ValueError, "SASL_MECHANISM"):
                kafka_client_config("broker:9094")

    def test_live_simulator_emits_controlled_revenue_drop_event(self):
        from opspulse.streaming import create_live_event

        event = create_live_event(20, random.Random(360))
        self.assertEqual(event["event_type"], "order.created")
        self.assertEqual(event["payload"]["anomaly"], "revenue_drop")


if __name__ == "__main__":
    unittest.main()
