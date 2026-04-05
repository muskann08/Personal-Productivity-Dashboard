from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
DB_PATH = BASE_DIR / "instance" / "database.db"
DB_PATH.parent.mkdir(exist_ok=True)

HOST = "127.0.0.1"
PORT = 5000

NAV_ITEMS = [
    ("dashboard", "Dashboard", "/dashboard"),
    ("notifications", "Notifications", "/notifications"),
    ("tasks", "Tasks", "/tasks"),
    ("habits", "Habits", "/habits"),
    ("goals", "Goals", "/goals"),
    ("analytics", "Analytics", "/analytics"),
    ("calendar", "Calendar", "/calendar"),
    ("settings", "Settings", "/settings"),
]

NAV_ICONS = {
    "dashboard": "&#8962;",
    "notifications": "&#128276;",
    "tasks": "&#9998;",
    "habits": "&#128293;",
    "goals": "&#127919;",
    "analytics": "&#128202;",
    "calendar": "&#128197;",
    "settings": "&#9881;",
}
