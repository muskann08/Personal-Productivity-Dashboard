import http.client
import threading
import time
import urllib.parse
import unittest
from pathlib import Path

from ppd import config, db, handler


def request(port, cookies, method, path, data=None, expected=(200, 303)):
    conn = http.client.HTTPConnection(config.HOST, port, timeout=10)
    headers = {}
    body = None
    if cookies:
        headers["Cookie"] = "; ".join(f"{key}={value}" for key, value in cookies.items())
    if data is not None:
        body = urllib.parse.urlencode(data)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conn.request(method, path, body=body, headers=headers)
    response = conn.getresponse()
    payload = response.read().decode("utf-8", errors="replace")
    for header, value in response.getheaders():
        if header.lower() != "set-cookie":
            continue
        name, cookie_value = value.split(";", 1)[0].split("=", 1)
        if cookie_value:
            cookies[name] = cookie_value
        else:
            cookies.pop(name, None)
    conn.close()
    if response.status not in expected:
        raise AssertionError(f"{method} {path} returned {response.status}: {payload[:400]}")
    return payload


class SmokeTest(unittest.TestCase):
    def test_full_app_smoke(self):
        workspace = Path(__file__).resolve().parents[1]
        smoke_db = workspace / "instance" / "smoke-test.db"
        if smoke_db.exists():
            smoke_db.unlink()

        original_db_path = config.DB_PATH
        original_db_module_path = db.DB_PATH
        config.DB_PATH = smoke_db
        db.DB_PATH = smoke_db
        db.init_db()

        server = handler.ThreadingHTTPServer((config.HOST, 0), handler.AppHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        time.sleep(0.2)

        cookies = {}

        try:
            request(port, cookies, "GET", "/")
            request(port, cookies, "GET", "/login")
            request(
                port,
                cookies,
                "POST",
                "/signup",
                {"email": "smoke-test@example.com", "password": "StrongPass1!"},
            )
            request(port, cookies, "GET", "/")
            for path in ["/dashboard", "/notifications", "/tasks", "/habits", "/goals", "/analytics", "/calendar", "/settings"]:
                payload = request(port, cookies, "GET", path)
                self.assertNotIn("{{", payload, f"Unresolved template marker found on {path}")

            request(port, cookies, "POST", "/dashboard/quick-task", {"title": "Quick item"})
            request(
                port,
                cookies,
                "POST",
                "/tasks/add",
                {
                    "title": "Deep work",
                    "description": "Finish smoke test",
                    "category": "Work",
                    "priority": "High",
                    "due_date": "2026-04-02",
                },
            )
            task = db.one("SELECT id FROM tasks WHERE title = ?", ("Deep work",))
            request(port, cookies, "POST", f"/tasks/toggle?id={task['id']}")
            request(port, cookies, "GET", f"/tasks/edit?id={task['id']}")
            request(
                port,
                cookies,
                "POST",
                f"/tasks/update?id={task['id']}",
                {
                    "title": "Deep work updated",
                    "description": "Updated",
                    "category": "Work",
                    "priority": "Medium",
                    "due_date": "2026-04-03",
                },
            )

            request(
                port,
                cookies,
                "POST",
                "/habits/add",
                {"title": "Read", "description": "20 minutes", "target_days": "5"},
            )
            habit = db.one("SELECT id FROM habits WHERE title = ?", ("Read",))
            request(port, cookies, "POST", f"/habits/toggle?id={habit['id']}")

            request(
                port,
                cookies,
                "POST",
                "/goals/add",
                {
                    "title": "Launch",
                    "description": "Ship improvements",
                    "target_value": "10",
                    "current_value": "2",
                    "deadline": "2026-04-20",
                },
            )
            goal = db.one("SELECT id FROM goals WHERE title = ?", ("Launch",))
            request(
                port,
                cookies,
                "POST",
                f"/goals/update?id={goal['id']}",
                {"current_value": "7", "deadline": "2026-04-21"},
            )
            request(
                port,
                cookies,
                "POST",
                "/settings/reminders",
                {"pending_enabled": "yes", "reminder_hour": "8"},
            )

            request(
                port,
                cookies,
                "POST",
                "/calendar/add-task",
                {
                    "title": "Calendar task",
                    "description": "Scheduled",
                    "category": "Calendar",
                    "priority": "Low",
                    "due_date": "2026-04-05",
                    "month": "2026-04",
                },
            )

            for path in [
                "/dashboard",
                "/notifications",
                "/tasks?status=completed",
                "/tasks?priority=Medium",
                "/habits",
                "/goals",
                "/analytics",
                "/calendar?month=2026-04&date=2026-04-05&view=week",
                "/settings",
            ]:
                payload = request(port, cookies, "GET", path)
                self.assertNotIn("{{", payload, f"Unresolved template marker found on {path}")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            config.DB_PATH = original_db_path
            db.DB_PATH = original_db_module_path
            try:
                smoke_db.unlink()
            except PermissionError:
                pass


if __name__ == "__main__":
    unittest.main()
