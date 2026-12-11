import unittest
from datetime import date

from opspulse.intelligence import forecast_series, z_score_anomaly


class IntelligenceTests(unittest.TestCase):
    def test_forecast_returns_requested_horizon_and_nonnegative_bounds(self):
        forecasts = forecast_series(
            [10, 12, 8, 10, 10, 10, 10],
            start_date=date(2026, 12, 1),
            horizon=7,
        )
        self.assertEqual(len(forecasts), 7)
        self.assertEqual(forecasts[0]["forecast_date"], date(2026, 12, 2))
        self.assertTrue(all(item["lower_bound"] >= 0 for item in forecasts))

    def test_forecast_rejects_empty_history_and_invalid_horizon(self):
        with self.assertRaisesRegex(ValueError, "historical"):
            forecast_series([], start_date=date(2026, 12, 1))
        with self.assertRaisesRegex(ValueError, "horizon"):
            forecast_series([1], start_date=date(2026, 12, 1), horizon=0)

    def test_z_score_flags_material_drop_and_ignores_normal_variation(self):
        self.assertTrue(z_score_anomaly([100, 102, 98, 101, 99], 50)["is_anomaly"])
        self.assertFalse(z_score_anomaly([100, 102, 98, 101, 99], 100)["is_anomaly"])


if __name__ == "__main__":
    unittest.main()
