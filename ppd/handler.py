from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
from urllib.parse import quote_plus
from urllib.parse import parse_qs, urlparse

from .auth import build_cookie, clear_cookie, create_session, current_user, normalize_email, parse_cookies, password_hash, password_needs_upgrade, session_cookie, validate_email, validate_password, verify_password
from .config import HOST, PORT, STATIC_DIR
from .db import init_db, insert, one, run
from .emailer import maybe_send_pending_reminder, send_pending_email, send_summary_email, update_reminder_settings
from .google_auth import exchange_google_code, google_auth_link, google_oauth_ready, google_state_token, google_user_profile
from .pages import analytics_page, auth_page, calendar_page, dashboard_page, edit_task_page, goals_page, habits_page, notifications_page, settings_page, tasks_page
from .scheduler import start_email_scheduler
from .utils import now, parse_form, q, safe_date, to_int


class AppHandler(BaseHTTPRequestHandler):
    def apply_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'",
        )

    def require_user(self):
        user = current_user(self)
        if user is None:
            self.redirect("/login?message=Please+login+to+continue.&kind=error")
            return None
        return user

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        user = current_user(self)
        if path == "/":
            return self.redirect("/dashboard" if user else "/login")
        if path == "/login":
            if user:
                return self.redirect("/dashboard")
            return self.html(auth_page("login", q(query, "message"), q(query, "kind", "info"), q(query, "email")))
        if path == "/signup":
            if user:
                return self.redirect("/dashboard")
            return self.html(auth_page("signup", q(query, "message"), q(query, "kind", "info"), q(query, "email")))
        if path == "/auth/google/start":
            if user:
                return self.redirect("/dashboard")
            return self.handle_google_start()
        if path == "/auth/google/callback":
            if user:
                return self.redirect("/dashboard")
            return self.handle_google_callback(query)
        if path == "/static/style.css":
            return self.file(STATIC_DIR / "style.css", "text/css; charset=utf-8")
        if path == "/static/script.js":
            return self.file(STATIC_DIR / "script.js", "application/javascript; charset=utf-8")
        user = self.require_user()
        if user is None:
            return
        try:
            maybe_send_pending_reminder(user)
        except Exception:
            pass
        if path == "/dashboard":
            return self.html(dashboard_page(user, q(query, "message"), q(query, "kind", "info")))
        if path == "/notifications":
            return self.html(notifications_page(user, q(query, "message"), q(query, "kind", "info")))
        if path == "/tasks":
            return self.html(tasks_page(user, q(query, "message"), q(query, "kind", "info"), q(query, "status", "all"), q(query, "priority", "all"), q(query, "date"), q(query, "search")))
        if path == "/tasks/edit":
            return self.html(edit_task_page(user, to_int(q(query, "id", "0")), q(query, "message"), q(query, "kind", "info")))
        if path == "/habits":
            return self.html(habits_page(user, q(query, "message"), q(query, "kind", "info")))
        if path == "/goals":
            return self.html(goals_page(user, q(query, "message"), q(query, "kind", "info")))
        if path == "/analytics":
            return self.html(analytics_page(user, q(query, "message"), q(query, "kind", "info")))
        if path == "/calendar":
            return self.html(calendar_page(user, q(query, "message"), q(query, "kind", "info"), q(query, "month"), q(query, "date"), q(query, "view", "month")))
        if path == "/settings":
            return self.html(settings_page(user, q(query, "message"), q(query, "kind", "info")))
        self.send_error(HTTPStatus.NOT_FOUND, "Page not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        form = parse_form(self)
        if path == "/signup":
            return self.handle_signup(form)
        if path == "/login":
            return self.handle_login(form)
        if path == "/logout":
            return self.handle_logout()
        user = self.require_user()
        if user is None:
            return
        if path == "/dashboard/quick-task":
            title = form.get("title", "").strip()
            if title:
                run("INSERT INTO tasks (user_id, title, description, category, priority, status, due_date, created_at) VALUES (?, ?, '', 'Quick Task', 'Medium', 'Pending', NULL, ?)", (user["id"], title, now()))
                return self.redirect("/dashboard?message=Quick+task+added.&kind=success")
            return self.redirect("/dashboard?message=Task+title+is+required.&kind=error")
        if path == "/calendar/add-task":
            title = form.get("title", "").strip()
            due_date = safe_date(form.get("due_date"))
            month_value = form.get("month", "")
            if title and due_date:
                run("INSERT INTO tasks (user_id, title, description, category, priority, status, due_date, created_at) VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)", (user["id"], title, form.get("description", "").strip(), form.get("category", "").strip() or "Calendar", form.get("priority", "Medium"), due_date, now()))
                return self.redirect(f"/calendar?month={month_value}&date={due_date}&message=Calendar+task+added.&kind=success")
            return self.redirect(f"/calendar?month={month_value}&date={form.get('due_date', '')}&message=Task+title+and+date+are+required.&kind=error")
        if path == "/tasks/add":
            title = form.get("title", "").strip()
            if title:
                run("INSERT INTO tasks (user_id, title, description, category, priority, status, due_date, created_at) VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)", (user["id"], title, form.get("description", "").strip(), form.get("category", "").strip() or "General", form.get("priority", "Medium"), safe_date(form.get("due_date")), now()))
                return self.redirect("/tasks?message=Task+added+successfully.&kind=success")
            return self.redirect("/tasks?message=Task+title+is+required.&kind=error")
        if path == "/tasks/toggle":
            return self.handle_task_toggle(user["id"], to_int(q(query, "id", "0")))
        if path == "/tasks/delete":
            run("DELETE FROM tasks WHERE id = ? AND user_id = ?", (to_int(q(query, "id", "0")), user["id"]))
            return self.redirect("/tasks?message=Task+deleted.&kind=info")
        if path == "/tasks/update":
            return self.handle_task_update(user["id"], to_int(q(query, "id", "0")), form)
        if path == "/habits/add":
            title = form.get("title", "").strip()
            if title:
                run("INSERT INTO habits (user_id, title, description, target_days, created_at) VALUES (?, ?, ?, ?, ?)", (user["id"], title, form.get("description", "").strip(), max(1, min(7, to_int(form.get("target_days", "7"), 7))), now()))
                return self.redirect("/habits?message=Habit+added+successfully.&kind=success")
            return self.redirect("/habits?message=Habit+title+is+required.&kind=error")
        if path == "/habits/toggle":
            return self.handle_habit_toggle(user["id"], to_int(q(query, "id", "0")))
        if path == "/habits/delete":
            return self.handle_habit_delete(user["id"], to_int(q(query, "id", "0")))
        if path == "/goals/add":
            title = form.get("title", "").strip()
            if title:
                target = max(1, to_int(form.get("target_value", "10"), 10))
                current = min(target, max(0, to_int(form.get("current_value", "0"), 0)))
                created_at = now()
                goal_id = insert(
                    "INSERT INTO goals (user_id, title, description, target_value, current_value, deadline, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (user["id"], title, form.get("description", "").strip(), target, current, safe_date(form.get("deadline")), created_at),
                )
                run("INSERT INTO goal_updates (goal_id, previous_value, current_value, created_at) VALUES (?, ?, ?, ?)", (goal_id, 0, current, created_at))
                return self.redirect("/goals?message=Goal+added+successfully.&kind=success")
            return self.redirect("/goals?message=Goal+title+is+required.&kind=error")
        if path == "/goals/update":
            return self.handle_goal_update(user["id"], to_int(q(query, "id", "0")), form)
        if path == "/goals/delete":
            run("DELETE FROM goal_updates WHERE goal_id = ?", (to_int(q(query, "id", "0")),))
            run("DELETE FROM goals WHERE id = ? AND user_id = ?", (to_int(q(query, "id", "0")), user["id"]))
            return self.redirect("/goals?message=Goal+deleted.&kind=info")
        if path == "/notifications/send-summary":
            try:
                send_summary_email(user)
                return self.redirect("/notifications?message=Summary+email+sent.&kind=success")
            except Exception as error:
                return self.redirect(f"/notifications?message={quote_plus(str(error))}&kind=error")
        if path == "/notifications/send-pending":
            try:
                send_pending_email(user)
                return self.redirect("/notifications?message=Pending+task+email+sent.&kind=success")
            except Exception as error:
                return self.redirect(f"/notifications?message={quote_plus(str(error))}&kind=error")
        if path == "/settings/reminders":
            enabled = form.get("pending_enabled") == "yes"
            reminder_hour = to_int(form.get("reminder_hour", "8"), 8)
            update_reminder_settings(user["id"], enabled, reminder_hour)
            return self.redirect("/settings?message=Reminder+settings+updated.&kind=success")
        self.send_error(HTTPStatus.NOT_FOUND, "Page not found")

    def handle_signup(self, form):
        email = normalize_email(form.get("email", ""))
        password = form.get("password", "")
        email_error = validate_email(email)
        password_error = validate_password(password)
        if email_error:
            return self.html(auth_page("signup", email_error, "error", email))
        if password_error:
            return self.html(auth_page("signup", password_error, "error", email))
        if one("SELECT id FROM users WHERE email = ?", (email,)):
            return self.html(auth_page("signup", "User already exists.", "error", email))
        run(
            "INSERT INTO users (email, password_hash, auth_provider, email_verified, created_at) VALUES (?, ?, 'local', 0, ?)",
            (email, password_hash(password), now()),
        )
        user = one("SELECT id, email FROM users WHERE email = ?", (email,))
        token = create_session(user["id"], True)
        return self.redirect("/dashboard?message=Account+created+successfully.&kind=success", [session_cookie(token, True)])

    def handle_login(self, form):
        email = normalize_email(form.get("email", ""))
        password = form.get("password", "")
        remember_me = form.get("remember_me") == "yes"
        email_error = validate_email(email)
        if email_error:
            return self.html(auth_page("login", email_error, "error", email))
        if not password:
            return self.html(auth_page("login", "Password is required.", "error", email))
        user = one("SELECT * FROM users WHERE email = ?", (email,))
        if user is None or not verify_password(password, user["password_hash"]):
            return self.html(auth_page("login", "Invalid email or password.", "error", email))
        if password_needs_upgrade(user["password_hash"]):
            run(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash(password), user["id"]),
            )
        token = create_session(user["id"], remember_me)
        return self.redirect("/dashboard?message=Login+successful.&kind=success", [session_cookie(token, remember_me)])

    def handle_google_start(self):
        if not google_oauth_ready():
            return self.redirect("/login?message=Google+sign-in+is+not+configured+yet.&kind=error")
        state = google_state_token()
        return self.redirect(
            google_auth_link(state),
            [build_cookie("ppd_google_state", state, max_age=600)],
        )

    def handle_google_callback(self, query):
        state = q(query, "state")
        code = q(query, "code")
        provider_error = q(query, "error")
        cookies = parse_cookies(self)
        cookie_state = cookies["ppd_google_state"].value if "ppd_google_state" in cookies else ""
        clear_state_cookie = clear_cookie("ppd_google_state")

        if not google_oauth_ready():
            return self.redirect("/login?message=Google+sign-in+is+not+configured+yet.&kind=error", [clear_state_cookie])
        if provider_error:
            return self.redirect("/login?message=Google+login+was+cancelled.&kind=error", [clear_state_cookie])
        if not state or not cookie_state or not secrets.compare_digest(state, cookie_state):
            return self.redirect("/login?message=Google+login+state+could+not+be+verified.&kind=error", [clear_state_cookie])
        if not code:
            return self.redirect("/login?message=Google+login+did+not+return+a+code.&kind=error", [clear_state_cookie])

        try:
            token_data = exchange_google_code(code)
            profile = google_user_profile(token_data.get("access_token", ""))
        except RuntimeError as error:
            return self.redirect(f"/login?message={quote_plus(str(error))}&kind=error", [clear_state_cookie])

        email = normalize_email(profile.get("email", ""))
        google_sub = str(profile.get("sub", "")).strip()
        email_verified = bool(profile.get("email_verified"))
        if not google_sub or not email_verified or validate_email(email):
            return self.redirect("/login?message=Google+account+email+could+not+be+verified.&kind=error", [clear_state_cookie])

        user = one("SELECT * FROM users WHERE google_sub = ?", (google_sub,))
        if user is None:
            user = one("SELECT * FROM users WHERE email = ?", (email,))
            if user and user["google_sub"] and user["google_sub"] != google_sub:
                return self.redirect("/login?message=That+email+is+already+linked+to+another+Google+account.&kind=error", [clear_state_cookie])
            if user:
                run(
                    "UPDATE users SET google_sub = ?, email_verified = 1 WHERE id = ?",
                    (google_sub, user["id"]),
                )
            else:
                run(
                    "INSERT INTO users (email, password_hash, auth_provider, google_sub, email_verified, created_at) VALUES (?, '', 'google', ?, 1, ?)",
                    (email, google_sub, now()),
                )
            user = one("SELECT * FROM users WHERE email = ?", (email,))
        else:
            if user["email"] != email:
                existing_email = one("SELECT id FROM users WHERE email = ? AND id != ?", (email, user["id"]))
                if existing_email is None:
                    run(
                        "UPDATE users SET email = ?, email_verified = 1 WHERE id = ?",
                        (email, user["id"]),
                    )
            else:
                run("UPDATE users SET email_verified = 1 WHERE id = ?", (user["id"],))
            user = one("SELECT * FROM users WHERE id = ?", (user["id"],))

        token = create_session(user["id"], True)
        return self.redirect(
            "/dashboard?message=Google+login+successful.&kind=success",
            [session_cookie(token, True), clear_state_cookie],
        )

    def handle_logout(self):
        cookies = parse_cookies(self)
        if "ppd_session" in cookies:
            run("DELETE FROM sessions WHERE token = ?", (cookies["ppd_session"].value,))
        return self.redirect("/login?message=Logged+out+successfully.&kind=info", [clear_cookie("ppd_session")])

    def handle_task_toggle(self, user_id, task_id):
        task = one("SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))
        if task:
            if task["status"] == "Done":
                run("UPDATE tasks SET status = 'Pending', completed_at = NULL WHERE id = ? AND user_id = ?", (task_id, user_id))
            else:
                run("UPDATE tasks SET status = 'Done', completed_at = ? WHERE id = ? AND user_id = ?", (now(), task_id, user_id))
        return self.redirect("/tasks?message=Task+updated.&kind=success")

    def handle_task_update(self, user_id, task_id, form):
        title = form.get("title", "").strip()
        if title:
            run("UPDATE tasks SET title = ?, description = ?, category = ?, priority = ?, due_date = ? WHERE id = ? AND user_id = ?", (title, form.get("description", "").strip(), form.get("category", "").strip() or "General", form.get("priority", "Medium"), safe_date(form.get("due_date")), task_id, user_id))
            return self.redirect("/tasks?message=Task+updated+successfully.&kind=success")
        return self.redirect(f"/tasks/edit?id={task_id}&message=Task+title+is+required.&kind=error")

    def handle_habit_toggle(self, user_id, habit_id):
        habit = one("SELECT id FROM habits WHERE id = ? AND user_id = ?", (habit_id, user_id))
        if habit:
            today = date.today().isoformat()
            existing = one("SELECT id FROM habit_logs WHERE habit_id = ? AND completed_on = ?", (habit_id, today))
            if existing:
                run("DELETE FROM habit_logs WHERE id = ?", (existing["id"],))
            else:
                run("INSERT INTO habit_logs (habit_id, completed_on, created_at) VALUES (?, ?, ?)", (habit_id, today, now()))
        return self.redirect("/habits?message=Habit+updated.&kind=success")

    def handle_habit_delete(self, user_id, habit_id):
        habit = one("SELECT id FROM habits WHERE id = ? AND user_id = ?", (habit_id, user_id))
        if habit:
            run("DELETE FROM habit_logs WHERE habit_id = ?", (habit_id,))
            run("DELETE FROM habits WHERE id = ? AND user_id = ?", (habit_id, user_id))
        return self.redirect("/habits?message=Habit+deleted.&kind=info")

    def handle_goal_update(self, user_id, goal_id, form):
        goal = one("SELECT * FROM goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
        if goal:
            target = max(goal["target_value"], 1)
            current = min(target, max(0, to_int(form.get("current_value", str(goal["current_value"])), goal["current_value"])))
            deadline_value = safe_date(form.get("deadline")) if "deadline" in form else goal["deadline"]
            run("UPDATE goals SET current_value = ?, deadline = ? WHERE id = ? AND user_id = ?", (current, deadline_value, goal_id, user_id))
            if current != goal["current_value"]:
                run("INSERT INTO goal_updates (goal_id, previous_value, current_value, created_at) VALUES (?, ?, ?, ?)", (goal_id, goal["current_value"], current, now()))
        return self.redirect("/goals?message=Goal+updated.&kind=success")

    def html(self, text):
        data = text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.apply_security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def file(self, path, content_type):
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.apply_security_headers()
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, location, cookies=None):
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.apply_security_headers()
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()


def run_server():
    init_db()
    start_email_scheduler()
    server = ThreadingHTTPServer((HOST, PORT), AppHandler)
    print(f"Server running at http://{HOST}:{PORT}")
    server.serve_forever()
