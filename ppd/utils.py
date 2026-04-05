import html
import re
from datetime import datetime
from urllib.parse import parse_qs, urlencode

from .config import TEMPLATES_DIR


def now():
    return datetime.now().isoformat(timespec="seconds")


def safe_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def show_date(value):
    if not value:
        return "Not set"
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return value


def esc(value):
    return html.escape(str(value or ""))


def load(name):
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def strip_template_tokens(value):
    return re.sub(r"\{\{[a-zA-Z0-9_]+\}\}", "", value)


def q(query, key, default=""):
    return query.get(key, [default])[0]


def to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def build_query(**kwargs):
    return urlencode({key: value for key, value in kwargs.items() if value is not None})


def parse_form(handler):
    size = int(handler.headers.get("Content-Length", "0"))
    body = handler.rfile.read(size).decode("utf-8")
    parsed = parse_qs(body)
    return {key: values[0] for key, values in parsed.items()}
