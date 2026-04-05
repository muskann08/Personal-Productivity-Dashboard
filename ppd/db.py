import sqlite3
from contextlib import closing

from .config import DB_PATH


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column(conn, table_name, column_name, definition):
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def init_db():
    with closing(db()) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "email TEXT NOT NULL UNIQUE, "
            "password_hash TEXT NOT NULL, "
            "auth_provider TEXT NOT NULL DEFAULT 'local', "
            "google_sub TEXT, "
            "email_verified INTEGER NOT NULL DEFAULT 0, "
            "created_at TEXT NOT NULL)"
        )
        conn.execute("CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, token TEXT NOT NULL UNIQUE, remember_me INTEGER DEFAULT 0, expires_at TEXT, created_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT DEFAULT '', category TEXT DEFAULT 'General', priority TEXT DEFAULT 'Medium', status TEXT DEFAULT 'Pending', due_date TEXT, created_at TEXT NOT NULL, completed_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS habits (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT DEFAULT '', target_days INTEGER DEFAULT 7, created_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS habit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, habit_id INTEGER NOT NULL, completed_on TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS goals (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT DEFAULT '', target_value INTEGER DEFAULT 100, current_value INTEGER DEFAULT 0, deadline TEXT, created_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS goal_updates (id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id INTEGER NOT NULL, previous_value INTEGER NOT NULL DEFAULT 0, current_value INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS reminder_settings ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "user_id INTEGER NOT NULL UNIQUE, "
            "pending_enabled INTEGER NOT NULL DEFAULT 0, "
            "reminder_hour INTEGER NOT NULL DEFAULT 8, "
            "last_sent_on TEXT, "
            "last_sent_at TEXT, "
            "created_at TEXT NOT NULL)"
        )
        ensure_column(conn, "users", "auth_provider", "TEXT NOT NULL DEFAULT 'local'")
        ensure_column(conn, "users", "google_sub", "TEXT")
        ensure_column(conn, "users", "email_verified", "INTEGER NOT NULL DEFAULT 0")
        ensure_column(conn, "tasks", "user_id", "INTEGER")
        ensure_column(conn, "habits", "user_id", "INTEGER")
        ensure_column(conn, "goals", "user_id", "INTEGER")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL")
        conn.commit()


def one(sql, params=()):
    with closing(db()) as conn:
        return conn.execute(sql, params).fetchone()


def all_rows(sql, params=()):
    with closing(db()) as conn:
        return conn.execute(sql, params).fetchall()


def run(sql, params=()):
    with closing(db()) as conn:
        conn.execute(sql, params)
        conn.commit()


def insert(sql, params=()):
    with closing(db()) as conn:
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.lastrowid
