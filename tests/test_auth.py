import hashlib
import http.client
import os
import threading
import time
import unittest
from pathlib import Path

from ppd import auth, config, db, handler
from tests.test_smoke import request


class AuthHelpersTest(unittest.TestCase):
    def test_password_hash_supports_current_and_legacy_formats(self):
        current_hash = auth.password_hash("StrongPass1!")
        legacy_hash = "legacysalt$" + hashlib.pbkdf2_hmac(
            "sha256",
            b"StrongPass1!",
            b"legacysalt",
            120000,
        ).hex()

        self.assertTrue(auth.verify_password("StrongPass1!", current_hash))
        self.assertTrue(auth.verify_password("StrongPass1!", legacy_hash))
        self.assertFalse(auth.verify_password("WrongPass1!", current_hash))
        self.assertTrue(auth.password_needs_upgrade(legacy_hash))
        self.assertFalse(auth.password_needs_upgrade(current_hash))

    def test_validate_password_requires_special_character(self):
        self.assertEqual(auth.validate_password("StrongPass1"), "Password must include a special character.")
        self.assertEqual(auth.validate_password("StrongPass1!"), "")

    def test_secure_cookie_flag_can_be_enabled(self):
        original_value = os.environ.get("PPD_COOKIE_SECURE")
        os.environ["PPD_COOKIE_SECURE"] = "true"
        try:
            cookie = auth.session_cookie("token-value", remember_me=True)
        finally:
            if original_value is None:
                os.environ.pop("PPD_COOKIE_SECURE", None)
            else:
                os.environ["PPD_COOKIE_SECURE"] = original_value
        self.assertIn("Secure", cookie)
        self.assertIn("HttpOnly", cookie)


class LoginSecurityFlowTest(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parents[1]
        self.test_db = workspace / "instance" / "test-auth.db"
        if self.test_db.exists():
            self.test_db.unlink()

        self.original_db_path = config.DB_PATH
        self.original_db_module_path = db.DB_PATH
        config.DB_PATH = self.test_db
        db.DB_PATH = self.test_db
        db.init_db()

    def tearDown(self):
        config.DB_PATH = self.original_db_path
        db.DB_PATH = self.original_db_module_path
        try:
            self.test_db.unlink()
        except PermissionError:
            pass

    def test_login_does_not_reveal_if_email_exists_and_sets_security_headers(self):
        db.run(
            "INSERT INTO users (email, password_hash, auth_provider, email_verified, created_at) VALUES (?, ?, 'local', 0, ?)",
            ("known@example.com", auth.password_hash("StrongPass1!"), "2026-04-05T10:00:00"),
        )
        server = handler.ThreadingHTTPServer((config.HOST, 0), handler.AppHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        time.sleep(0.2)
        try:
            cookies = {}
            payload = request(
                port,
                cookies,
                "POST",
                "/login",
                {"email": "missing@example.com", "password": "StrongPass1!"},
            )
            self.assertIn("Invalid email or password.", payload)

            conn = http.client.HTTPConnection(config.HOST, port, timeout=10)
            conn.request("GET", "/login")
            response = conn.getresponse()
            response.read()
            headers = dict(response.getheaders())
            conn.close()
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(headers.get("X-Frame-Options"), "DENY")
            self.assertIn("frame-ancestors 'none'", headers.get("Content-Security-Policy", ""))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
