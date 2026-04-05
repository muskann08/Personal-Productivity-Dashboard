import json
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage

from .config import BASE_DIR
from .db import all_rows, one, run
from .utils import now


LOCAL_EMAIL_CONFIG = BASE_DIR / "instance" / "email.local.json"
REMINDER_HOUR_CHOICES = (
    (8, "08:00 AM"),
    (20, "08:00 PM"),
)
DEFAULT_REMINDER_HOUR = REMINDER_HOUR_CHOICES[0][0]


def compact_secret(value):
    return "".join(str(value or "").split())


def local_smtp_config():
    if not LOCAL_EMAIL_CONFIG.exists():
        return {}
    try:
        data = json.loads(LOCAL_EMAIL_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        "host": str(data.get("host", "")).strip(),
        "port": str(data.get("port", "587")).strip(),
        "username": str(data.get("username", "")).strip(),
        "password": str(data.get("password", "")).strip(),
        "sender": str(data.get("sender", "")).strip(),
        "use_tls": str(data.get("use_tls", "true")).strip(),
    }


def smtp_config():
    local_config = local_smtp_config()
    host = os.getenv("PPD_SMTP_HOST", local_config.get("host", "")).strip()
    port_text = os.getenv("PPD_SMTP_PORT", local_config.get("port", "587")).strip()
    username = os.getenv("PPD_SMTP_USER", local_config.get("username", "")).strip()
    password = compact_secret(os.getenv("PPD_SMTP_PASS", local_config.get("password", "")))
    sender = os.getenv("PPD_EMAIL_FROM", local_config.get("sender", username)).strip()
    use_tls = os.getenv("PPD_SMTP_USE_TLS", local_config.get("use_tls", "true")).strip().lower() != "false"
    try:
        port = int(port_text)
    except ValueError:
        port = 587
    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "sender": sender,
        "use_tls": use_tls,
    }


def smtp_ready():
    config = smtp_config()
    return all(config[key] for key in ["host", "port", "username", "password", "sender"])


def smtp_status_text():
    config = smtp_config()
    if smtp_ready():
        return f'Ready ({config["sender"]} via {config["host"]}:{config["port"]})'
    return "Not configured"


def normalize_reminder_hour(value):
    try:
        hour = int(value)
    except (TypeError, ValueError):
        return DEFAULT_REMINDER_HOUR
    allowed_hours = {hour_value for hour_value, _ in REMINDER_HOUR_CHOICES}
    return hour if hour in allowed_hours else DEFAULT_REMINDER_HOUR


def reminder_hour_label(value):
    hour = normalize_reminder_hour(value)
    for hour_value, label in REMINDER_HOUR_CHOICES:
        if hour_value == hour:
            return label
    return REMINDER_HOUR_CHOICES[0][1]


def ensure_reminder_settings(user_id):
    settings = one("SELECT * FROM reminder_settings WHERE user_id = ?", (user_id,))
    if settings is None:
        run(
            "INSERT INTO reminder_settings (user_id, pending_enabled, reminder_hour, last_sent_on, last_sent_at, created_at) VALUES (?, 0, ?, NULL, NULL, ?)",
            (user_id, DEFAULT_REMINDER_HOUR, now()),
        )
        settings = one("SELECT * FROM reminder_settings WHERE user_id = ?", (user_id,))
    normalized_hour = normalize_reminder_hour(settings["reminder_hour"])
    if settings["reminder_hour"] != normalized_hour:
        run(
            "UPDATE reminder_settings SET reminder_hour = ? WHERE user_id = ?",
            (normalized_hour, user_id),
        )
        settings = one("SELECT * FROM reminder_settings WHERE user_id = ?", (user_id,))
    return settings


def update_reminder_settings(user_id, pending_enabled, reminder_hour):
    ensure_reminder_settings(user_id)
    run(
        "UPDATE reminder_settings SET pending_enabled = ?, reminder_hour = ? WHERE user_id = ?",
        (1 if pending_enabled else 0, normalize_reminder_hour(reminder_hour), user_id),
    )


def pending_tasks(user_id):
    return all_rows(
        "SELECT title, due_date, priority, category FROM tasks WHERE user_id = ? AND status != 'Done' ORDER BY CASE WHEN due_date IS NULL THEN 1 ELSE 0 END, due_date ASC, created_at DESC",
        (user_id,),
    )


def task_groups(user_id):
    tasks = pending_tasks(user_id)
    current_date = datetime.now().date()
    today = current_date.isoformat()
    tomorrow = current_date.fromordinal(current_date.toordinal() + 1).isoformat()
    overdue = [task for task in tasks if task["due_date"] and task["due_date"] < today]
    due_today = [task for task in tasks if task["due_date"] == today]
    due_tomorrow = [task for task in tasks if task["due_date"] == tomorrow]
    return tasks, overdue, due_today, due_tomorrow


def summary_email_content(user_email, user_id):
    tasks, overdue, due_today, due_tomorrow = task_groups(user_id)
    subject = f"Daily Productivity Summary - {datetime.now().date().isoformat()}"
    lines = [
        f"Hello {user_email},",
        "",
        f"You currently have {len(tasks)} pending task(s).",
        f"- Overdue: {len(overdue)}",
        f"- Due today: {len(due_today)}",
        f"- Due tomorrow: {len(due_tomorrow)}",
        "",
        "Top pending tasks:",
    ]
    for task in tasks[:8]:
        due_text = f" | Due {task['due_date']}" if task["due_date"] else ""
        lines.append(f"- {task['title']} | {task['priority']} priority | {task['category']}{due_text}")
    if not tasks:
        lines.append("- No pending tasks. Great work.")
    return subject, "\n".join(lines)


def pending_email_content(user_email, user_id):
    tasks, overdue, due_today, due_tomorrow = task_groups(user_id)
    subject = f"Pending Task Reminder - {datetime.now().date().isoformat()}"
    lines = [
        f"Hello {user_email},",
        "",
        "Here is your pending work reminder.",
        f"Overdue tasks: {len(overdue)}",
        f"Due today: {len(due_today)}",
        f"Due tomorrow: {len(due_tomorrow)}",
        f"Total pending: {len(tasks)}",
        "",
        "Tasks to review:",
    ]
    for task in tasks[:10]:
        due_text = f" | Due {task['due_date']}" if task["due_date"] else ""
        lines.append(f"- {task['title']} | {task['priority']} priority | {task['category']}{due_text}")
    if not tasks:
        lines.append("- No pending tasks right now.")
    return subject, "\n".join(lines)


def send_email(recipient, subject, body):
    if not smtp_ready():
        raise RuntimeError("SMTP is not configured. Add PPD_SMTP_HOST, PPD_SMTP_PORT, PPD_SMTP_USER, PPD_SMTP_PASS, and PPD_EMAIL_FROM.")
    config = smtp_config()
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(config["host"], config["port"], timeout=20) as server:
        if config["use_tls"]:
            server.starttls()
        server.login(config["username"], config["password"])
        server.send_message(message)


def send_summary_email(user):
    subject, body = summary_email_content(user["email"], user["id"])
    send_email(user["email"], subject, body)


def send_pending_email(user):
    subject, body = pending_email_content(user["email"], user["id"])
    send_email(user["email"], subject, body)


def maybe_send_pending_reminder(user, current_time=None):
    settings = ensure_reminder_settings(user["id"])
    if not settings["pending_enabled"] or not smtp_ready():
        return False
    current_time = current_time or datetime.now()
    today = current_time.date().isoformat()
    scheduled_hour = normalize_reminder_hour(settings["reminder_hour"])
    scheduled_time = current_time.replace(hour=scheduled_hour, minute=0, second=0, microsecond=0)
    if settings["last_sent_on"] == today or current_time < scheduled_time:
        return False
    tasks = pending_tasks(user["id"])
    if not tasks:
        return False
    send_pending_email(user)
    run(
        "UPDATE reminder_settings SET last_sent_on = ?, last_sent_at = ? WHERE user_id = ?",
        (today, now(), user["id"]),
    )
    return True


def send_due_pending_reminders(current_time=None):
    current_time = current_time or datetime.now()
    sent_total = 0
    for user in all_rows("SELECT id, email FROM users ORDER BY id ASC"):
        if maybe_send_pending_reminder(user, current_time=current_time):
            sent_total += 1
    return sent_total
