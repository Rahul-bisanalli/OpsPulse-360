import unittest

from opspulse.auth import decode_token, issue_token


class AuthTests(unittest.TestCase):
    def test_signed_token_round_trips_role_and_subject(self):
        token = issue_token("executive", "executive", "test-signing-key")
        claims = decode_token(token, "test-signing-key")
        self.assertEqual(claims["sub"], "executive")
        self.assertEqual(claims["role"], "executive")

    def test_token_rejects_tampering_and_wrong_signing_key(self):
        token = issue_token("operations", "operations", "test-signing-key")
        with self.assertRaisesRegex(ValueError, "signature"):
            decode_token(token, "different-key")
        header, payload, _signature = token.split(".")
        with self.assertRaisesRegex(ValueError, "signature"):
            decode_token(f"{header}.{payload}.YWJj", "test-signing-key")

    def test_token_rejects_expired_lifetime(self):
        token = issue_token("executive", "executive", "test-signing-key", lifetime_seconds=-1)
        with self.assertRaisesRegex(ValueError, "expired"):
            decode_token(token, "test-signing-key")


if __name__ == "__main__":
    unittest.main()
