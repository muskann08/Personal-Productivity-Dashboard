import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta
from http.cookies import SimpleCookie

from .db import one, run
from .utils import now

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_HASH_NAME = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS = 240000


def normalize_email(email):
    return str(email or "").strip().lower()


def password_hash(password, salt=None, iterations=PASSWORD_HASH_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)).hex()
    return f"{PASSWORD_HASH_NAME}${int(iterations)}${salt}${digest}"


def verify_password(password, stored_value):
    value = str(stored_value or "")
    parts = value.split("$")
    if len(parts) == 4 and parts[0] == PASSWORD_HASH_NAME:
        _, iteration_text, salt, expected = parts
        try:
            iterations = int(iteration_text)
        except ValueError:
            return False
        actual = password_hash(password, salt, iterations).split("$", 3)[3]
        return secrets.compare_digest(actual, expected)
    if len(parts) == 2:
        salt, expected = parts
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000).hex()
        return secrets.compare_digest(digest, expected)
    return False


def password_needs_upgrade(stored_value):
    value = str(stored_value or "")
    parts = value.split("$")
    if len(parts) != 4 or parts[0] != PASSWORD_HASH_NAME:
        return True
    try:
        return int(parts[1]) < PASSWORD_HASH_ITERATIONS
    except ValueError:
        return True


def validate_email(email):
    email = normalize_email(email)
    if not email:
        return "Email is required."
    if len(email) > 254 or ".." in email:
        return "Enter a valid email address."
    if not EMAIL_RE.match(email):
        return "Enter a valid email address."
    local_part, _, domain = email.rpartition("@")
    if not local_part or not domain or domain.startswith(".") or domain.endswith("."):
        return "Enter a valid email address."
    return ""


def validate_password(password):
    if not password:
        return "Password is required."
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must include an uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include a lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include a number."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must include a special character."
    return ""


def parse_cookies(handler):
    cookie = SimpleCookie()
    cookie.load(handler.headers.get("Cookie", ""))
    return cookie


def current_user(handler):
    cookies = parse_cookies(handler)
    if "ppd_session" not in cookies:
        return None
    token = cookies["ppd_session"].value
    session = one(
        "SELECT sessions.token, sessions.expires_at, users.id, users.email "
        "FROM sessions JOIN users ON users.id = sessions.user_id "
        "WHERE sessions.token = ?",
        (token,),
    )
    if session is None:
        return None
    if session["expires_at"] and session["expires_at"] < now():
        run("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    return session


def create_session(user_id, remember_me):
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(days=30)).isoformat(timespec="seconds") if remember_me else None
    run(
        "INSERT INTO sessions (user_id, token, remember_me, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, token, int(remember_me), expires_at, now()),
    )
    return token


def cookie_secure_enabled():
    return os.getenv("PPD_COOKIE_SECURE", "false").strip().lower() == "true"


def build_cookie(name, value, max_age=None):
    parts = [f"{name}={value}", "Path=/", "HttpOnly", "SameSite=Lax"]
    if cookie_secure_enabled():
        parts.append("Secure")
    if max_age is not None:
        parts.append(f"Max-Age={int(max_age)}")
    return "; ".join(parts)


def session_cookie(token, remember_me):
    max_age = 30 * 24 * 60 * 60 if remember_me else None
    return build_cookie("ppd_session", token, max_age=max_age)


def clear_cookie(name):
    return build_cookie(name, "", max_age=0)
