import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from ppd import config, db, emailer
from ppd.utils import now


class ReminderDeliveryTest(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parents[1]
        self.test_db = workspace / "instance" / "test-emailer.db"
        if self.test_db.exists():
            self.test_db.unlink()

        self.original_db_path = config.DB_PATH
        self.original_db_module_path = db.DB_PATH
        config.DB_PATH = self.test_db
        db.DB_PATH = self.test_db
        db.init_db()

        self.user_id = db.insert(
            "INSERT INTO users (email, password_hash, auth_provider, email_verified, created_at) VALUES (?, ?, 'local', 1, ?)",
            ("reminder@example.com", "hashed", now()),
        )
        db.run(
            "INSERT INTO tasks (user_id, title, description, category, priority, status, due_date, created_at) VALUES (?, ?, '', 'Work', 'Medium', 'Pending', NULL, ?)",
            (self.user_id, "Follow up", now()),
        )
        emailer.update_reminder_settings(self.user_id, True, 8)
        self.user = db.one("SELECT id, email FROM users WHERE id = ?", (self.user_id,))

    def tearDown(self):
        config.DB_PATH = self.original_db_path
        db.DB_PATH = self.original_db_module_path
        try:
            self.test_db.unlink()
        except PermissionError:
            pass

    def test_sends_after_scheduled_hour_if_not_already_sent(self):
        check_time = datetime(2026, 4, 5, 9, 15, 0)
        with patch("ppd.emailer.smtp_ready", return_value=True), patch("ppd.emailer.send_pending_email") as send_pending_email:
            sent = emailer.maybe_send_pending_reminder(self.user, current_time=check_time)

        self.assertTrue(sent)
        send_pending_email.assert_called_once_with(self.user)
        settings = db.one("SELECT last_sent_on FROM reminder_settings WHERE user_id = ?", (self.user_id,))
        self.assertEqual(settings["last_sent_on"], "2026-04-05")

    def test_does_not_send_before_scheduled_hour(self):
        check_time = datetime(2026, 4, 5, 7, 59, 0)
        with patch("ppd.emailer.smtp_ready", return_value=True), patch("ppd.emailer.send_pending_email") as send_pending_email:
            sent = emailer.maybe_send_pending_reminder(self.user, current_time=check_time)

        self.assertFalse(sent)
        send_pending_email.assert_not_called()

    def test_does_not_send_twice_on_same_day(self):
        db.run(
            "UPDATE reminder_settings SET last_sent_on = ?, last_sent_at = ? WHERE user_id = ?",
            ("2026-04-05", "2026-04-05T08:00:00", self.user_id),
        )
        check_time = datetime(2026, 4, 5, 10, 0, 0)
        with patch("ppd.emailer.smtp_ready", return_value=True), patch("ppd.emailer.send_pending_email") as send_pending_email:
            sent = emailer.maybe_send_pending_reminder(self.user, current_time=check_time)

        self.assertFalse(sent)
        send_pending_email.assert_not_called()
