import json
import secrets
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import BASE_DIR, HOST, PORT

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_OAUTH_CONFIG = BASE_DIR / "instance" / "google_oauth.local.json"


def local_google_config():
    if not GOOGLE_OAUTH_CONFIG.exists():
        return {}
    try:
        data = json.loads(GOOGLE_OAUTH_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        "client_id": str(data.get("client_id", "")).strip(),
        "client_secret": str(data.get("client_secret", "")).strip(),
        "redirect_uri": str(data.get("redirect_uri", "")).strip(),
    }


def google_oauth_config():
    import os

    local_config = local_google_config()
    return {
        "client_id": os.getenv("PPD_GOOGLE_CLIENT_ID", local_config.get("client_id", "")).strip(),
        "client_secret": os.getenv("PPD_GOOGLE_CLIENT_SECRET", local_config.get("client_secret", "")).strip(),
        "redirect_uri": os.getenv(
            "PPD_GOOGLE_REDIRECT_URI",
            local_config.get("redirect_uri") or f"http://{HOST}:{PORT}/auth/google/callback",
        ).strip(),
    }


def google_oauth_ready():
    config = google_oauth_config()
    return all(config.values())


def google_state_token():
    return secrets.token_urlsafe(32)


def google_auth_link(state):
    config = google_oauth_config()
    query = urlencode(
        {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "select_account",
        }
    )
    return f"{GOOGLE_AUTH_URL}?{query}"


def exchange_google_code(code):
    config = google_oauth_config()
    payload = urlencode(
        {
            "code": code,
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "redirect_uri": config["redirect_uri"],
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    request = Request(
        GOOGLE_TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Google login could not complete right now.") from error


def google_user_profile(access_token):
    request = Request(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Google account details could not be verified.") from error
