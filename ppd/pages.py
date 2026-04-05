import calendar as month_calendar
import json
from datetime import date, datetime, timedelta

from .config import NAV_ICONS, NAV_ITEMS, STATIC_DIR
from .db import all_rows, one
from .emailer import REMINDER_HOUR_CHOICES, ensure_reminder_settings, pending_tasks, reminder_hour_label, smtp_status_text
from .google_auth import google_oauth_ready
from .utils import build_query, esc, load, show_date, strip_template_tokens


def static_asset_version():
    assets = [STATIC_DIR / "style.css", STATIC_DIR / "script.js"]
    existing = [int(path.stat().st_mtime) for path in assets if path.exists()]
    return str(max(existing, default=1))


def base_page(active, title, kicker, content, user_email="", user_id=None, message="", kind="info"):
    page = load("base.html")
    nav = "".join(
        f'<a href="{href}" class="sidebar-link{" is-active" if key == active else ""}"><span class="sidebar-link__icon">{NAV_ICONS.get(key, label[:2].upper())}</span><span class="sidebar-link__label">{label}</span></a>'
        for key, label, href in NAV_ITEMS
    )
    flash = f'<div class="flash flash--{kind}">{esc(message)}</div>' if message else ""
    notifications, email_link, pending_email_link = notification_items(user_id) if user_id else ([], "", "")
    user_name = user_email.split("@", 1)[0].replace(".", " ").replace("_", " ").title() if user_email else "User"
    hour = datetime.now().hour
    greeting = "Good Morning" if hour < 12 else "Good Afternoon" if hour < 18 else "Good Evening"
    preview_items = "".join(
        f'<article class="notification-item notification-item--{item["kind"]}"><strong>{esc(item["title"])}</strong><span>{esc(item["text"])}</span></article>'
        for item in notifications[:3]
    ) or '<div class="empty-state">No notifications yet.</div>'
    values = {
        "page_title": title,
        "page_slug": active,
        "asset_version": static_asset_version(),
        "page_kicker": kicker,
        "today_label": date.today().strftime("%d %b %Y"),
        "nav_links": nav,
        "user_email": esc(user_email),
        "user_name": esc(user_name),
        "greeting_text": greeting,
        "notification_count": str(len(notifications)),
        "notification_preview": preview_items,
        "notification_link": "/notifications",
        "email_summary_link": email_link,
        "pending_email_link": pending_email_link,
        "streak_value": str(completion_streak(user_id) if user_id else 0),
        "flash": flash,
        "content": content,
    }
    for key, value in values.items():
        page = page.replace(f"{{{{{key}}}}}", value)
    return strip_template_tokens(page)


def auth_page(mode, message="", kind="info", email_value=""):
    page = load("auth.html")
    flash = f'<div class="flash flash--{kind}">{esc(message)}</div>' if message else ""
    google_block = (
        '<div class="auth-alt"><div class="auth-divider"><span>or</span></div><a href="/auth/google/start" class="btn btn--secondary auth-google-btn">Continue with Google</a></div>'
        if google_oauth_ready()
        else '<div class="auth-alt auth-alt--muted"><p>Google sign-in becomes available after adding Google OAuth client settings.</p></div>'
    )
    values = {
        "page_title": "Login" if mode == "login" else "Sign Up",
        "asset_version": static_asset_version(),
        "auth_heading": "Welcome back" if mode == "login" else "Create your account",
        "form_action": "/login" if mode == "login" else "/signup",
        "submit_label": "Login" if mode == "login" else "Create Account",
        "remember_me": '<label class="remember-line"><input type="checkbox" name="remember_me" value="yes"> <span>Remember me</span></label>' if mode == "login" else "",
        "switch_text": "Don't have an account?" if mode == "login" else "Already have an account?",
        "switch_link": "/signup" if mode == "login" else "/login",
        "switch_label": "Create account" if mode == "login" else "Login here",
        "flash": flash,
        "email_value": esc(email_value),
        "google_login_block": google_block,
        "password_rules_text": "At least 8 characters with uppercase, lowercase, a number, and a special character.",
    }
    for key, value in values.items():
        page = page.replace(f"{{{{{key}}}}}", value)
    return strip_template_tokens(page)


def task_data(user_id):
    tasks = all_rows("SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    total = len(tasks)
    completed = sum(row["status"] == "Done" for row in tasks)
    pending = total - completed
    overdue = sum(1 for row in tasks if row["status"] != "Done" and row["due_date"] and row["due_date"] < date.today().isoformat())
    productivity = int((completed / total) * 100) if total else 0
    return tasks, {"total": total, "completed": completed, "pending": pending, "overdue": overdue, "productivity": productivity}


def habit_data(user_id):
    habits = all_rows("SELECT * FROM habits WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    today = date.today()
    week = [today - timedelta(days=i) for i in range(6, -1, -1)]
    cards = []
    for habit in habits:
        logs = {row["completed_on"] for row in all_rows("SELECT completed_on FROM habit_logs WHERE habit_id = ?", (habit["id"],))}
        week_count = sum(day.isoformat() in logs for day in week)
        cards.append(
            {
                "habit": habit,
                "completed_today": today.isoformat() in logs,
                "week_count": week_count,
                "progress": min(100, int((week_count / max(habit["target_days"], 1)) * 100)),
                "week_view": [{"label": day.strftime("%a")[0], "done": day.isoformat() in logs, "is_today": day == today} for day in week],
            }
        )
    stats = {"total": len(cards), "completed_today": sum(item["completed_today"] for item in cards), "best_week": max((item["week_count"] for item in cards), default=0)}
    return cards, stats


def goal_data(user_id):
    goals = all_rows("SELECT * FROM goals WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    cards = []
    for goal in goals:
        target = max(goal["target_value"], 1)
        progress = min(100, int((goal["current_value"] / target) * 100))
        cards.append({"goal": goal, "progress": progress, "status": "Completed" if progress >= 100 else "In Progress"})
    stats = {"total": len(cards), "completed": sum(item["progress"] >= 100 for item in cards), "average": int(sum(item["progress"] for item in cards) / len(cards)) if cards else 0}
    return cards, stats


def recent_activity(user_id):
    items = []
    for task in all_rows("SELECT title, status, created_at, completed_at FROM tasks WHERE user_id = ? ORDER BY created_at DESC LIMIT 6", (user_id,)):
        if task["completed_at"]:
            items.append((task["completed_at"], f'Task completed: {task["title"]}'))
        else:
            items.append((task["created_at"], f'Task created: {task["title"]}'))
    for habit in all_rows(
        "SELECT habits.title, habit_logs.completed_on, habit_logs.created_at "
        "FROM habit_logs JOIN habits ON habits.id = habit_logs.habit_id "
        "WHERE habits.user_id = ? ORDER BY habit_logs.created_at DESC LIMIT 6",
        (user_id,),
    ):
        items.append((habit["created_at"], f'Habit marked done: {habit["title"]}'))
    for goal in all_rows("SELECT title, current_value, target_value, created_at FROM goals WHERE user_id = ? ORDER BY created_at DESC LIMIT 6", (user_id,)):
        items.append((goal["created_at"], f'Goal updated: {goal["title"]} ({goal["current_value"]}/{goal["target_value"]})'))
    items.sort(key=lambda item: item[0] or "", reverse=True)
    return items[:6]


def month_shift(year, month, step):
    month += step
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return year, month


def completion_streak(user_id):
    completed_days = sorted(
        {
            row["completed_at"][:10]
            for row in all_rows("SELECT completed_at FROM tasks WHERE user_id = ? AND completed_at IS NOT NULL", (user_id,))
            if row["completed_at"]
        },
        reverse=True,
    )
    streak = 0
    cursor = date.today()
    for day_text in completed_days:
        day_value = datetime.strptime(day_text, "%Y-%m-%d").date()
        if day_value == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif day_value == cursor - timedelta(days=1) and streak == 0:
            streak += 1
            cursor = day_value - timedelta(days=1)
        elif day_value < cursor:
            break
    return streak


def streak_details(tasks):
    completed_days = sorted(
        {
            task["completed_at"][:10]
            for task in tasks
            if task["completed_at"]
        },
        reverse=True,
    )
    current_streak = 0
    best_streak = 0
    streak_run = 0
    previous_day = None
    for day_text in completed_days:
        day_value = datetime.strptime(day_text, "%Y-%m-%d").date()
        if previous_day is None:
            streak_run = 1
        elif previous_day - timedelta(days=1) == day_value:
            streak_run += 1
        elif previous_day != day_value:
            streak_run = 1
        best_streak = max(best_streak, streak_run)
        previous_day = day_value

    cursor = date.today()
    completed_day_set = set(completed_days)
    while cursor.isoformat() in completed_day_set:
        current_streak += 1
        cursor -= timedelta(days=1)
    if current_streak == 0 and (date.today() - timedelta(days=1)).isoformat() in completed_day_set:
        current_streak = 1

    completed_today = sum(1 for task in tasks if task["completed_at"] and task["completed_at"][:10] == date.today().isoformat())
    active_days_last_week = 0
    week_marks = []
    for offset in range(6, -1, -1):
        current_day = date.today() - timedelta(days=offset)
        done = current_day.isoformat() in completed_day_set
        active_days_last_week += 1 if done else 0
        week_marks.append(
            f'<span class="streak-dot{" is-active" if done else ""}{" is-today" if current_day == date.today() else ""}" title="{current_day.strftime("%a %d %b")}">{current_day.strftime("%a")[0]}</span>'
        )

    last_completed_on = completed_days[0] if completed_days else ""
    if current_streak > 1:
        streak_status = "You are building momentum with back-to-back task completions."
    elif current_streak == 1 and completed_today:
        streak_status = "Nice work. Today is counting toward your streak."
    elif last_completed_on:
        streak_status = "Complete one task today to keep your consistency moving."
    else:
        streak_status = "Finish a task to start your first streak."

    return {
        "current_streak": current_streak,
        "best_streak": best_streak,
        "completed_today": completed_today,
        "active_days_last_week": active_days_last_week,
        "last_completed_label": show_date(last_completed_on) if last_completed_on else "No completions yet",
        "status_text": streak_status,
        "week_marks": "".join(week_marks),
    }


def notification_items(user_id):
    tasks = all_rows("SELECT title, status, due_date, completed_at FROM tasks WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    today = date.today()
    completed_today = sum(1 for task in tasks if task["completed_at"] and task["completed_at"][:10] == today.isoformat())
    total_today_target = max(1, min(8, len(tasks) if tasks else 8))
    items = [{"title": "Daily Summary", "text": f"You completed {completed_today}/{total_today_target} tasks today.", "kind": "progress"}]
    overdue = [task for task in tasks if task["status"] != "Done" and task["due_date"] and task["due_date"] < today.isoformat()]
    due_today = [task for task in tasks if task["status"] != "Done" and task["due_date"] == today.isoformat()]
    due_soon = [task for task in tasks if task["status"] != "Done" and task["due_date"] == (today + timedelta(days=1)).isoformat()]
    incomplete = [task for task in tasks if task["status"] != "Done"]
    if overdue:
        items.append({"title": "Overdue Warning", "text": f"{len(overdue)} task(s) are overdue and need attention.", "kind": "overdue"})
    if due_today:
        items.append({"title": "Due Today", "text": f"{len(due_today)} task(s) are due today.", "kind": "pending"})
    if due_soon:
        items.append({"title": "Due Date Alert", "text": f"{len(due_soon)} task(s) are due tomorrow.", "kind": "pending"})
    if incomplete:
        items.append({"title": "Incomplete Tasks", "text": f"{len(incomplete)} task(s) are still pending.", "kind": "pending"})
    return items, "/notifications/send-summary", "/notifications/send-pending"


def notification_rows(items):
    return "".join(
        f'<article class="notification-item notification-item--{item["kind"]} premium-card"><strong>{esc(item["title"])}</strong><span>{esc(item["text"])}</span></article>'
        for item in items
    ) or '<div class="empty-state">No notifications yet.</div>'


def completion_history(tasks, days=7):
    labels = []
    values = []
    for offset in range(days - 1, -1, -1):
        current = date.today() - timedelta(days=offset)
        labels.append(current.strftime("%a"))
        values.append(sum(1 for task in tasks if task["completed_at"] and task["completed_at"][:10] == current.isoformat()))
    return labels, values


def weekly_history(tasks, weeks=4):
    labels = []
    values = []
    for offset in range(weeks - 1, -1, -1):
        week_end = date.today() - timedelta(days=date.today().weekday()) - timedelta(weeks=offset) + timedelta(days=6)
        week_start = week_end - timedelta(days=6)
        labels.append(week_start.strftime("%d %b"))
        values.append(sum(1 for task in tasks if task["completed_at"] and week_start.isoformat() <= task["completed_at"][:10] <= week_end.isoformat()))
    return labels, values


def normalize_date_text(value):
    return (value or "")[:10]


def daily_count_series(date_texts, days=7):
    normalized = [normalize_date_text(value) for value in date_texts if value]
    labels = []
    values = []
    for offset in range(days - 1, -1, -1):
        current = date.today() - timedelta(days=offset)
        current_key = current.isoformat()
        labels.append(current.strftime("%a"))
        values.append(sum(day == current_key for day in normalized))
    return labels, values


def weekly_count_series(date_texts, weeks=4):
    normalized = [normalize_date_text(value) for value in date_texts if value]
    labels = []
    values = []
    for offset in range(weeks - 1, -1, -1):
        week_end = date.today() - timedelta(days=date.today().weekday()) - timedelta(weeks=offset) + timedelta(days=6)
        week_start = week_end - timedelta(days=6)
        labels.append(week_start.strftime("%d %b"))
        values.append(sum(1 for day in normalized if week_start.isoformat() <= day <= week_end.isoformat()))
    return labels, values


def monthly_count_series(date_texts, months=4):
    normalized = [normalize_date_text(value) for value in date_texts if value]
    labels = []
    values = []
    current_year = date.today().year
    current_month = date.today().month
    for offset in range(months - 1, -1, -1):
        year_value, month_value = month_shift(current_year, current_month, -offset)
        month_start = date(year_value, month_value, 1)
        next_year, next_month = month_shift(year_value, month_value, 1)
        month_end = date(next_year, next_month, 1) - timedelta(days=1)
        labels.append(month_start.strftime("%b"))
        values.append(sum(1 for day in normalized if month_start.isoformat() <= day <= month_end.isoformat()))
    return labels, values


def daily_sum_series(entries, days=7):
    labels = []
    values = []
    normalized = [(normalize_date_text(day), amount) for day, amount in entries if day]
    for offset in range(days - 1, -1, -1):
        current = date.today() - timedelta(days=offset)
        current_key = current.isoformat()
        labels.append(current.strftime("%a"))
        values.append(sum(amount for day, amount in normalized if day == current_key))
    return labels, values


def weekly_sum_series(entries, weeks=4):
    labels = []
    values = []
    normalized = [(normalize_date_text(day), amount) for day, amount in entries if day]
    for offset in range(weeks - 1, -1, -1):
        week_end = date.today() - timedelta(days=date.today().weekday()) - timedelta(weeks=offset) + timedelta(days=6)
        week_start = week_end - timedelta(days=6)
        labels.append(week_start.strftime("%d %b"))
        values.append(sum(amount for day, amount in normalized if week_start.isoformat() <= day <= week_end.isoformat()))
    return labels, values


def monthly_sum_series(entries, months=4):
    labels = []
    values = []
    normalized = [(normalize_date_text(day), amount) for day, amount in entries if day]
    current_year = date.today().year
    current_month = date.today().month
    for offset in range(months - 1, -1, -1):
        year_value, month_value = month_shift(current_year, current_month, -offset)
        month_start = date(year_value, month_value, 1)
        next_year, next_month = month_shift(year_value, month_value, 1)
        month_end = date(next_year, next_month, 1) - timedelta(days=1)
        labels.append(month_start.strftime("%b"))
        values.append(sum(amount for day, amount in normalized if month_start.isoformat() <= day <= month_end.isoformat()))
    return labels, values


def dashboard_calendar_preview(tasks):
    upcoming = []
    today = date.today()
    for offset in range(7):
        current = today + timedelta(days=offset)
        current_tasks = [task for task in tasks if task["due_date"] == current.isoformat() and task["status"] != "Done"]
        upcoming.append(
            {
                "day": current.strftime("%a"),
                "date": current.day,
                "count": len(current_tasks),
                "is_today": offset == 0,
            }
        )
    return "".join(
        f'<div class="calendar-mini-day{" is-today" if item["is_today"] else ""}"><span>{item["day"]}</span><strong>{item["date"]}</strong><small>{item["count"]} due</small></div>'
        for item in upcoming
    )


def habit_preview_rows(cards):
    return "".join(
        f'<div class="preview-row"><div><strong>{esc(item["habit"]["title"])}</strong><span>{item["week_count"]}/{item["habit"]["target_days"]} days this week</span></div><div class="progress progress--small"><div class="progress__fill" style="width:{item["progress"]}%"></div></div></div>'
        for item in cards[:3]
    ) or '<div class="empty-state">Add habits to see weekly progress here.</div>'


def goal_preview_rows(cards):
    return "".join(
        f'<div class="preview-row"><div><strong>{esc(item["goal"]["title"])}</strong><span>{item["goal"]["current_value"]}/{item["goal"]["target_value"]}</span></div><div class="progress progress--small"><div class="progress__fill" style="width:{item["progress"]}%"></div></div></div>'
        for item in cards[:3]
    ) or '<div class="empty-state">Add goals to track progress from the dashboard.</div>'


def dashboard_page(user, message="", kind="info"):
    tasks, task_stats = task_data(user["id"])
    habits, habit_stats = habit_data(user["id"])
    goals, goal_stats = goal_data(user["id"])
    activity = recent_activity(user["id"])
    streak = completion_streak(user["id"])
    streak_info = streak_details(tasks)
    trend_labels, trend_values = completion_history(tasks)
    weekly_labels, weekly_values = weekly_history(tasks)
    daily_completed = sum(1 for task in tasks if task["completed_at"] and task["completed_at"][:10] == date.today().isoformat())
    daily_target = max(1, min(5, task_stats["pending"] + daily_completed if (task_stats["pending"] + daily_completed) else 3))
    daily_progress = min(100, int((daily_completed / daily_target) * 100))
    stats = "".join(
        f'<article class="stat-card premium-card"><span>{label}</span><h3 data-count-up>{value}</h3><p>{text}</p></article>'
        for label, value, text in [
            ("Tasks", task_stats["total"], "Total tasks"),
            ("Completed", task_stats["completed"], "Finished work"),
            ("Pending", task_stats["pending"], "Still in progress"),
            ("Productivity", f'{task_stats["productivity"]}%', "Based on task completion"),
        ]
    )
    task_cards = "".join(
        f'<div class="list-card premium-card"><div class="list-card__top"><h4>{esc(task["title"])}</h4><span class="badge badge--{task["status"].lower()}">{esc(task["status"])}</span></div><p>{esc(task["description"] or "No description added.")}</p><div class="meta-row"><span>{esc(task["category"])}</span><span>{esc(task["priority"])} priority</span><span>Due {esc(show_date(task["due_date"]))}</span></div></div>'
        for task in tasks[:4]
    ) or '<div class="empty-state">No tasks yet. Start by adding one.</div>'
    activity_cards = "".join(
        f'<div class="list-card premium-card"><div class="list-card__top"><h4>{esc(text)}</h4><span class="badge badge--progress">{esc(show_date(timestamp[:10])) if timestamp else "Now"}</span></div></div>'
        for timestamp, text in activity
    ) or '<div class="empty-state">No recent activity yet. Your next action will show up here.</div>'
    content = (
        load("dashboard.html")
        .replace("{{productivity}}", str(task_stats["productivity"]))
        .replace("{{stats_cards}}", stats)
        .replace("{{task_cards}}", task_cards)
        .replace("{{daily_progress}}", str(daily_progress))
        .replace("{{daily_completed}}", str(daily_completed))
        .replace("{{daily_target}}", str(daily_target))
        .replace("{{activity_cards}}", activity_cards)
        .replace("{{goal_total}}", str(goal_stats["total"]))
        .replace("{{habit_today}}", str(habit_stats["completed_today"]))
        .replace("{{streak_value}}", str(streak))
        .replace("{{streak_best_value}}", str(streak_info["best_streak"]))
        .replace("{{streak_today_value}}", str(streak_info["completed_today"]))
        .replace("{{streak_active_days}}", str(streak_info["active_days_last_week"]))
        .replace("{{streak_last_completed}}", esc(streak_info["last_completed_label"]))
        .replace("{{streak_status_text}}", esc(streak_info["status_text"]))
        .replace("{{streak_week_marks}}", streak_info["week_marks"])
        .replace("{{dashboard_calendar_preview}}", dashboard_calendar_preview(tasks))
        .replace("{{habit_preview_rows}}", habit_preview_rows(habits))
        .replace("{{goal_preview_rows}}", goal_preview_rows(goals))
        .replace("{{trend_labels}}", json.dumps(trend_labels))
        .replace("{{trend_values}}", json.dumps(trend_values))
        .replace("{{weekly_labels}}", json.dumps(weekly_labels))
        .replace("{{weekly_values}}", json.dumps(weekly_values))
        .replace("{{completion_values}}", json.dumps([task_stats["completed"], task_stats["pending"]]))
    )
    return base_page("dashboard", "Dashboard", "Overview", content, user["email"], user["id"], message, kind)


def notifications_page(user, message="", kind="info"):
    tasks, task_stats = task_data(user["id"])
    items, email_link, pending_email_link = notification_items(user["id"])
    overdue_count = sum(1 for task in tasks if task["status"] != "Done" and task["due_date"] and task["due_date"] < date.today().isoformat())
    due_today_count = sum(1 for task in tasks if task["status"] != "Done" and task["due_date"] == date.today().isoformat())
    smtp_state = smtp_status_text()
    summary = "".join(
        f'<div class="mini-card premium-card"><h4 data-count-up>{value}</h4><p>{label}</p></div>'
        for label, value in [
            ("Alerts", len(items)),
            ("Overdue tasks", overdue_count),
            ("Due today", due_today_count),
            ("Pending work", task_stats["pending"]),
        ]
    )
    content = (
        load("notifications.html")
        .replace("{{summary_cards}}", summary)
        .replace("{{notification_rows}}", notification_rows(items))
        .replace("{{email_summary_link}}", email_link)
        .replace("{{pending_email_link}}", pending_email_link)
        .replace("{{smtp_status}}", esc(smtp_state))
    )
    return base_page("notifications", "Notifications", "Updates", content, user["email"], user["id"], message, kind)


def tasks_page(user, message="", kind="info", filter_status="all", priority_filter="all", date_filter="", search_text=""):
    tasks, stats = task_data(user["id"])
    today = date.today().isoformat()
    search_text = search_text.strip().lower()
    visible = tasks
    if filter_status == "completed":
        visible = [task for task in tasks if task["status"] == "Done"]
    elif filter_status == "pending":
        visible = [task for task in tasks if task["status"] != "Done"]
    elif filter_status == "overdue":
        visible = [task for task in tasks if task["status"] != "Done" and task["due_date"] and task["due_date"] < today]
    if priority_filter != "all":
        visible = [task for task in visible if task["priority"].lower() == priority_filter.lower()]
    if date_filter:
        visible = [task for task in visible if (task["due_date"] or "") == date_filter]
    if search_text:
        visible = [task for task in visible if search_text in (task["title"] or "").lower() or search_text in (task["description"] or "").lower()]
    summary = "".join(f'<div class="mini-card premium-card"><h4 data-count-up>{value}</h4><p>{label}</p></div>' for label, value in [("Total tasks", stats["total"]), ("Completed", stats["completed"]), ("Overdue", stats["overdue"]), ("Productivity", f'{stats["productivity"]}%')])
    filters = "".join(f'<a href="/tasks?{build_query(status=key, priority=priority_filter, date=date_filter, search=search_text)}" class="filter-chip{" is-active" if filter_status == key else ""}">{label}</a>' for key, label in [("all", "All"), ("pending", "Pending"), ("completed", "Completed"), ("overdue", "Overdue")])

    def render_task(task):
        overdue_html = '<span class="badge badge--overdue">Overdue</span>' if task["status"] != "Done" and task["due_date"] and task["due_date"] < today else ""
        overdue_class = " is-overdue" if overdue_html else ""
        return (
            f'<article class="list-card list-card--large task-card premium-card{overdue_class}" draggable="true" data-task-card data-task-id="{task["id"]}" data-status="{task["status"].lower()}" data-toggle-url="/tasks/toggle?id={task["id"]}">'
            f'<div class="list-card__top"><div><h4>{esc(task["title"])}</h4><p>{esc(task["description"] or "No description added.")}</p></div>'
            f'<div class="task-badges"><span class="badge badge--{task["status"].lower()}">{esc(task["status"])}</span><span class="badge badge--priority-{task["priority"].lower()}">{esc(task["priority"])}</span>{overdue_html}</div></div>'
            f'<div class="meta-row"><span>{esc(task["category"])}</span><span>{esc(task["priority"])} priority</span><span>Due {esc(show_date(task["due_date"]))}</span></div>'
            f'<div class="action-row"><form method="post" action="/tasks/toggle?id={task["id"]}"><button class="btn btn--secondary" type="submit">{"Mark Pending" if task["status"] == "Done" else "Mark Complete"}</button></form><a href="/tasks/edit?id={task["id"]}" class="btn btn--ghost">Edit</a><form method="post" action="/tasks/delete?id={task["id"]}"><button class="btn btn--ghost" type="submit">Delete</button></form></div></article>'
        )

    pending_rows = "".join(render_task(task) for task in visible if task["status"] != "Done") or '<div class="empty-state">No pending tasks. Your queue is clear.</div>'
    completed_rows = "".join(render_task(task) for task in visible if task["status"] == "Done") or '<div class="empty-state">No completed tasks yet. Finish one to light this column up.</div>'
    options = "".join(f'<option value="{esc(category)}"></option>' for category in sorted({row["category"] for row in tasks if row["category"]} | {"Study", "Work", "Personal", "Health"}))
    priorities = "".join(f'<option value="{priority}">{priority}</option>' for priority in ["Low", "Medium", "High"])
    priority_options_filter = "".join(f'<option value="{value}"{" selected" if priority_filter == value else ""}>{label}</option>' for value, label in [("all", "All priorities"), ("High", "High"), ("Medium", "Medium"), ("Low", "Low")])
    content = (
        load("tasks.html")
        .replace("{{summary_cards}}", summary)
        .replace("{{filters}}", filters)
        .replace("{{category_options}}", options)
        .replace("{{priority_options}}", priorities)
        .replace("{{filter_priority_options}}", priority_options_filter)
        .replace("{{search_value}}", esc(search_text))
        .replace("{{date_value}}", esc(date_filter))
        .replace("{{pending_task_rows}}", pending_rows)
        .replace("{{completed_task_rows}}", completed_rows)
    )
    return base_page("tasks", "Tasks", "Task Manager", content, user["email"], user["id"], message, kind)


def edit_task_page(user, task_id, message="", kind="info"):
    task = one("SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user["id"]))
    if task is None:
        return tasks_page(user, "Task not found.", "error")
    categories = all_rows("SELECT category FROM tasks WHERE user_id = ?", (user["id"],))
    options = "".join(f'<option value="{esc(category)}"></option>' for category in sorted({row["category"] for row in categories if row["category"]} | {"Study", "Work", "Personal", "Health"}))
    priorities = "".join(f'<option value="{priority}"{" selected" if task["priority"] == priority else ""}>{priority}</option>' for priority in ["Low", "Medium", "High"])
    content = load("edit_task.html").replace("{{task_id}}", str(task_id)).replace("{{task_title}}", esc(task["title"])).replace("{{task_description}}", esc(task["description"] or "")).replace("{{task_category}}", esc(task["category"])).replace("{{task_due_date}}", task["due_date"] or "").replace("{{category_options}}", options).replace("{{priority_options}}", priorities)
    return base_page("tasks", "Edit Task", "Task Manager", content, user["email"], user["id"], message, kind)


def habits_page(user, message="", kind="info"):
    cards, stats = habit_data(user["id"])
    summary = "".join(f'<div class="mini-card premium-card"><h4 data-count-up>{value}</h4><p>{label}</p></div>' for label, value in [("Total habits", stats["total"]), ("Completed today", stats["completed_today"]), ("Best week", stats["best_week"])])
    rows = "".join(f'<article class="list-card list-card--large premium-card{" is-complete" if item["completed_today"] else ""}"><div class="list-card__top"><div><h4>{esc(item["habit"]["title"])}</h4><p>{esc(item["habit"]["description"] or "No description added.")}</p></div><span class="badge badge--progress">{item["progress"]}%</span></div><div class="habit-week">{"".join(f"<span class=\"habit-dot{' is-done' if day['done'] else ''}{' is-today' if day['is_today'] else ''}\" title=\"{day['label']}\">{day['label']}</span>" for day in item["week_view"])}</div><div class="progress"><div class="progress__fill" style="width:{item["progress"]}%"></div></div><div class="meta-row"><span>{item["week_count"]} this week</span><span>Target {item["habit"]["target_days"]} days</span><span class="habit-fire">&#128293; {item["week_count"]}</span></div><div class="action-row"><form method="post" action="/habits/toggle?id={item["habit"]["id"]}"><button class="btn btn--secondary" type="submit">{"Undo Today" if item["completed_today"] else "Mark Today Done"}</button></form><form method="post" action="/habits/delete?id={item["habit"]["id"]}"><button class="btn btn--ghost" type="submit">Delete</button></form></div></article>' for item in cards) or '<div class="empty-state">No habits yet. Add one and start a streak.</div>'
    content = load("habits.html").replace("{{summary_cards}}", summary).replace("{{habit_rows}}", rows)
    return base_page("habits", "Habits", "Habit Tracker", content, user["email"], user["id"], message, kind)


def goals_page(user, message="", kind="info"):
    cards, stats = goal_data(user["id"])
    summary = "".join(f'<div class="mini-card premium-card"><h4 data-count-up>{value}</h4><p>{label}</p></div>' for label, value in [("Total goals", stats["total"]), ("Completed", stats["completed"]), ("Average", f'{stats["average"]}%')])
    rows = "".join(f'<article class="list-card list-card--large premium-card goal-card{" is-complete" if item["progress"] >= 100 else ""}"><div class="list-card__top"><div><h4>{esc(item["goal"]["title"])}</h4><p>{esc(item["goal"]["description"] or "No description added.")}</p></div><span class="badge badge--progress">{item["progress"]}%</span></div><div class="progress"><div class="progress__fill" style="width:{item["progress"]}%"></div></div><div class="meta-row"><span>{item["goal"]["current_value"]} / {item["goal"]["target_value"]}</span><span>{esc(show_date(item["goal"]["deadline"]))}</span><span>{esc(item["status"])}</span></div><form method="post" action="/goals/update?id={item["goal"]["id"]}" class="inline-form"><label class="field"><span>Current value</span><input type="number" name="current_value" min="0" max="{item["goal"]["target_value"]}" value="{item["goal"]["current_value"]}"></label><label class="field"><span>Deadline</span><input type="date" name="deadline" value="{item["goal"]["deadline"] or ""}"></label><button class="btn btn--secondary" type="submit">Update</button></form><form method="post" action="/goals/delete?id={item["goal"]["id"]}"><button class="btn btn--ghost" type="submit">Delete</button></form></article>' for item in cards) or '<div class="empty-state">No goals yet. Start with one meaningful target.</div>'
    content = load("goals.html").replace("{{summary_cards}}", summary).replace("{{goal_rows}}", rows)
    return base_page("goals", "Goals", "Goal Tracking", content, user["email"], user["id"], message, kind)


def analytics_page(user, message="", kind="info"):
    tasks, task_stats = task_data(user["id"])
    habits, habit_stats = habit_data(user["id"])
    goals, goal_stats = goal_data(user["id"])
    task_completed_dates = [task["completed_at"] for task in tasks if task["completed_at"]]
    habit_log_dates = [row["completed_on"] for row in all_rows("SELECT habit_logs.completed_on FROM habit_logs JOIN habits ON habits.id = habit_logs.habit_id WHERE habits.user_id = ?", (user["id"],))]
    goal_update_rows = all_rows(
        "SELECT goal_updates.goal_id, goal_updates.previous_value, goal_updates.current_value, goal_updates.created_at "
        "FROM goal_updates JOIN goals ON goals.id = goal_updates.goal_id "
        "WHERE goals.user_id = ? ORDER BY goal_updates.created_at ASC",
        (user["id"],),
    )
    tracked_goal_ids = {row["goal_id"] for row in goal_update_rows}
    goal_progress_entries = [(row["created_at"], max(0, row["current_value"] - row["previous_value"])) for row in goal_update_rows]
    for goal in goals:
        goal_row = goal["goal"]
        if goal_row["id"] not in tracked_goal_ids:
            goal_progress_entries.append((goal_row["created_at"], max(0, goal_row["current_value"])))

    daily_labels, task_daily_values = daily_count_series(task_completed_dates)
    _, habit_daily_values = daily_count_series(habit_log_dates)
    _, goal_daily_values = daily_sum_series(goal_progress_entries)
    weekly_labels, task_weekly_values = weekly_count_series(task_completed_dates)
    _, habit_weekly_values = weekly_count_series(habit_log_dates)
    _, goal_weekly_values = weekly_sum_series(goal_progress_entries)
    monthly_labels, task_monthly_values = monthly_count_series(task_completed_dates)
    _, habit_monthly_values = monthly_count_series(habit_log_dates)
    _, goal_monthly_values = monthly_sum_series(goal_progress_entries)

    habit_consistency = int((sum(habit_daily_values) / max(len(daily_labels) * max(habit_stats["total"], 1), 1)) * 100) if habit_stats["total"] else 0
    goal_completion_rate = int((goal_stats["completed"] / goal_stats["total"]) * 100) if goal_stats["total"] else 0
    overall = int((task_stats["productivity"] + habit_consistency + goal_completion_rate) / 3) if (tasks or habits or goals) else 0

    stats = "".join(
        f'<article class="stat-card premium-card"><span>{label}</span><h3 data-count-up>{value}</h3><p>{text}</p></article>'
        for label, value, text in [
            ("Overall Score", f"{overall}%", "Combined performance across all areas"),
            ("Task Productivity", f'{task_stats["productivity"]}%', "Completed vs pending tasks"),
            ("Habit Consistency", f"{habit_consistency}%", "Check-ins across the last 7 days"),
            ("Goal Completion", f"{goal_completion_rate}%", "Goals fully reached"),
        ]
    )

    categories = {}
    for task in tasks:
        categories[task["category"]] = categories.get(task["category"], 0) + 1
    max_count = max(categories.values(), default=0)
    category_keys = sorted(categories.keys())
    top_category, top_category_count = max(categories.items(), key=lambda item: item[1], default=("No data", 0))
    workspace_daily_values = [task_daily_values[index] + habit_daily_values[index] + goal_daily_values[index] for index in range(len(daily_labels))]
    best_workspace_index = max(range(len(workspace_daily_values)), key=lambda index: workspace_daily_values[index], default=0)
    focus_totals = {
        "Tasks": sum(task_daily_values),
        "Habits": sum(habit_daily_values),
        "Goals": sum(goal_monthly_values),
    }
    focus_area, focus_total = max(focus_totals.items(), key=lambda item: item[1], default=("Tasks", 0))
    analytics_highlights = "".join(
        f'<article class="mini-card premium-card analytics-highlight"><span>{label}</span><strong>{value}</strong><p>{text}</p></article>'
        for label, value, text in [
            ("Focus leader", focus_area, f'{focus_total} recent tracked actions'),
            ("Best day", daily_labels[best_workspace_index] if daily_labels else "N/A", f'{workspace_daily_values[best_workspace_index] if workspace_daily_values else 0} combined actions'),
            ("Monthly goal push", sum(goal_monthly_values), "Progress units added across recent months"),
        ]
    )
    workspace_summary_cards = "".join(
        f'<article class="mini-card premium-card analytics-summary-card"><span>{label}</span><h4 data-count-up>{value}</h4><p>{text}</p></article>'
        for label, value, text in [
            ("Tasks", sum(task_daily_values), "Completed in the last 7 days"),
            ("Habits", sum(habit_daily_values), "Habit check-ins in the last 7 days"),
            ("Goal progress", sum(goal_monthly_values), "Units added across recent months"),
            ("Active goals", goal_stats["total"] - goal_stats["completed"], "Still in progress right now"),
        ]
    )
    category_rows = "".join(
        f'<div class="report-item premium-card"><div class="report-item__top"><span>{esc(label)}</span><strong data-count-up>{count}</strong></div><p>{int((count / task_stats["total"]) * 100) if task_stats["total"] else 0}% of all tasks</p><div class="progress progress--small"><div class="progress__fill" style="width:{int((count / max_count) * 100) if max_count else 0}%"></div></div></div>'
        for label, count in sorted(categories.items(), key=lambda item: item[1], reverse=True)
    ) or '<div class="empty-state">No task data yet. Complete a few tasks to unlock insights.</div>'
    insight_rows = "".join(
        card
        for card in [
            (
                f'<div class="report-item premium-card"><div class="report-item__top"><span>Pending tasks</span><strong>{task_stats["pending"]} open</strong></div><p>'
                + ("Bring down the pending list to lift overall task productivity." if task_stats["pending"] > task_stats["completed"] else "Pending work is under control. Keep momentum steady.")
                + "</p></div>"
            ),
            (
                f'<div class="report-item premium-card"><div class="report-item__top"><span>Habit rhythm</span><strong>{sum(habit_daily_values)} check-ins</strong></div><p>'
                + ("Habit activity is light this week. A few quick check-ins will improve consistency." if habit_stats["total"] and sum(habit_daily_values) < habit_stats["total"] * 3 else "Habit follow-through looks healthy across the week.")
                + "</p></div>"
            ),
            (
                f'<div class="report-item premium-card"><div class="report-item__top"><span>Goal momentum</span><strong>{sum(goal_monthly_values)} units added</strong></div><p>'
                + ("Update at least one goal soon to keep progress visible in the monthly trend." if goals and sum(goal_monthly_values) == 0 else "Goal progress is moving. Keep updating values to preserve momentum.")
                + "</p></div>"
            ),
        ]
    )
    content = (
        load("analytics.html")
        .replace("{{stats_cards}}", stats)
        .replace("{{analytics_highlights}}", analytics_highlights)
        .replace("{{workspace_summary_cards}}", workspace_summary_cards)
        .replace("{{category_rows}}", category_rows)
        .replace("{{insight_rows}}", insight_rows)
        .replace("{{daily_labels}}", json.dumps(daily_labels))
        .replace("{{task_daily_values}}", json.dumps(task_daily_values))
        .replace("{{habit_daily_values}}", json.dumps(habit_daily_values))
        .replace("{{goal_daily_values}}", json.dumps(goal_daily_values))
        .replace("{{weekly_labels}}", json.dumps(weekly_labels))
        .replace("{{task_weekly_values}}", json.dumps(task_weekly_values))
        .replace("{{habit_weekly_values}}", json.dumps(habit_weekly_values))
        .replace("{{goal_weekly_values}}", json.dumps(goal_weekly_values))
        .replace("{{monthly_labels}}", json.dumps(monthly_labels))
        .replace("{{task_monthly_values}}", json.dumps(task_monthly_values))
        .replace("{{habit_monthly_values}}", json.dumps(habit_monthly_values))
        .replace("{{goal_monthly_values}}", json.dumps(goal_monthly_values))
        .replace("{{completion_rate}}", str(task_stats["productivity"]))
        .replace("{{task_completed}}", str(task_stats["completed"]))
        .replace("{{task_pending}}", str(task_stats["pending"]))
        .replace("{{goal_completed}}", str(goal_stats["completed"]))
        .replace("{{goal_active}}", str(goal_stats["total"] - goal_stats["completed"]))
        .replace("{{goal_completion_rate}}", str(goal_completion_rate))
        .replace("{{category_labels}}", json.dumps(category_keys or ["No Data"]))
        .replace("{{category_values}}", json.dumps([categories[label] for label in category_keys] or [0]))
    )
    return base_page("analytics", "Analytics", "Reports", content, user["email"], user["id"], message, kind)


def calendar_page(user, message="", kind="info", month_value="", selected_date="", view_mode="month"):
    today = date.today()
    if month_value:
        try:
            current_year, current_month = map(int, month_value.split("-", 1))
        except ValueError:
            current_year, current_month = today.year, today.month
    else:
        current_year, current_month = today.year, today.month
    if selected_date:
        try:
            selected = datetime.strptime(selected_date, "%Y-%m-%d").date()
        except ValueError:
            selected = date(current_year, current_month, 1)
    else:
        selected = today if today.year == current_year and today.month == current_month else date(current_year, current_month, 1)

    tasks = all_rows("SELECT * FROM tasks WHERE user_id = ? AND due_date IS NOT NULL ORDER BY due_date ASC", (user["id"],))
    task_map = {}
    for task in tasks:
        task_map.setdefault(task["due_date"], []).append(task)
    cal = month_calendar.Calendar(firstweekday=0)
    month_days = cal.monthdatescalendar(current_year, current_month)
    if view_mode == "week":
        month_days = [week for week in month_days if selected in week] or [month_days[0]]
    cells = []
    for week in month_days:
        for day in week:
            day_key = day.isoformat()
            day_tasks = task_map.get(day_key, [])
            top_task = day_tasks[0] if day_tasks else None
            priority_class = f' calendar-day--{top_task["priority"].lower()}' if top_task else ""
            extra = " is-outside" if day.month != current_month else ""
            selected_class = " is-selected" if day == selected else ""
            overdue_class = " is-overdue" if day_key < today.isoformat() and any(task["status"] != "Done" for task in day_tasks) else ""
            preview = "".join(f'<span class="calendar-task">{esc(task["title"])}</span>' for task in day_tasks[:2])
            cells.append(f'<a href="/calendar?month={current_year:04d}-{current_month:02d}&date={day_key}&view={view_mode}" class="calendar-day{priority_class}{extra}{selected_class}{overdue_class}"><strong>{day.day}</strong><small>{len(day_tasks)} task{"s" if len(day_tasks) != 1 else ""}</small>{preview}</a>')
    selected_tasks = task_map.get(selected.isoformat(), [])
    selected_cards = "".join(f'<div class="list-card"><div class="list-card__top"><h4>{esc(item["title"])}</h4><span class="badge badge--priority-{item["priority"].lower()}">{esc(item["priority"])}</span></div><p>{esc(item["description"] or "No description added.")}</p><div class="meta-row"><span>{esc(item["category"])}</span><span>{esc(item["status"])}</span></div></div>' for item in selected_tasks) or '<div class="empty-state">No tasks on this date.</div>'
    prev_year, prev_month = month_shift(current_year, current_month, -1)
    next_year, next_month = month_shift(current_year, current_month, 1)
    content = load("calendar.html").replace("{{calendar_label}}", date(current_year, current_month, 1).strftime("%B %Y")).replace("{{prev_month}}", f"{prev_year:04d}-{prev_month:02d}").replace("{{next_month}}", f"{next_year:04d}-{next_month:02d}").replace("{{calendar_cells}}", "".join(cells)).replace("{{selected_date}}", selected.isoformat()).replace("{{selected_label}}", selected.strftime("%d %b %Y")).replace("{{selected_tasks}}", selected_cards).replace("{{view_month_class}}", "is-active" if view_mode == "month" else "").replace("{{view_week_class}}", "is-active" if view_mode == "week" else "").replace("{{month_value}}", f"{current_year:04d}-{current_month:02d}")
    return base_page("calendar", "Calendar", "Planner", content, user["email"], user["id"], message, kind)


def settings_page(user, message="", kind="info"):
    settings = ensure_reminder_settings(user["id"])
    pending_count = len(pending_tasks(user["id"]))
    reminder_status = "Enabled" if settings["pending_enabled"] else "Disabled"
    smtp_state = smtp_status_text()
    reminder_time = reminder_hour_label(settings["reminder_hour"])
    hour_options = "".join(
        f'<option value="{hour}"{" selected" if settings["reminder_hour"] == hour else ""}>{label}</option>'
        for hour, label in REMINDER_HOUR_CHOICES
    )
    content = (
        load("settings.html")
        .replace("{{user_email}}", esc(user["email"]))
        .replace("{{task_total}}", str(task_data(user["id"])[1]["total"]))
        .replace("{{goal_total}}", str(goal_data(user["id"])[1]["total"]))
        .replace("{{habit_total}}", str(habit_data(user["id"])[1]["total"]))
        .replace("{{smtp_status}}", esc(smtp_state))
        .replace("{{reminder_status}}", reminder_status)
        .replace("{{reminder_time_label}}", esc(reminder_time))
        .replace("{{pending_count}}", str(pending_count))
        .replace("{{last_sent_on}}", esc(settings["last_sent_on"] or "Not sent yet"))
        .replace("{{pending_enabled_yes_selected}}", "selected" if settings["pending_enabled"] else "")
        .replace("{{pending_enabled_no_selected}}", "" if settings["pending_enabled"] else "selected")
        .replace("{{reminder_hour_options}}", hour_options)
    )
    return base_page("settings", "Settings", "Account", content, user["email"], user["id"], message, kind)
