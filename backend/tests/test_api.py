import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from opspulse.api import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET": "test-key-not-for-production",
                "DEMO_EXECUTIVE_PASSWORD": "executive-test-password",
                "DEMO_OPERATIONS_PASSWORD": "operations-test-password",
            },
        )
        self.environment.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.environment.stop()

    def test_health_and_openapi_are_public(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)

    def test_login_issues_token_and_invalid_password_is_rejected(self):
        response = self.client.post(
            "/api/v1/auth/login",
            json={"username": "operations", "password": "operations-test-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["token_type"], "bearer")
        denied = self.client.post(
            "/api/v1/auth/login",
            json={"username": "operations", "password": "wrong"},
        )
        self.assertEqual(denied.status_code, 401)

    def test_protected_routes_require_token_and_enforce_alert_role(self):
        self.assertEqual(self.client.get("/api/v1/dashboard/kpis").status_code, 401)
        token = self.client.post(
            "/api/v1/auth/login",
            json={"username": "executive", "password": "executive-test-password"},
        ).json()["access_token"]
        response = self.client.patch(
            "/api/v1/alerts/42",
            headers={"Authorization": f"Bearer {token}"},
            json={"status": "RESOLVED"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
