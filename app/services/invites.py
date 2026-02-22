import secrets
import string
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings

CODE_ALPHABET = string.ascii_uppercase + string.digits


def generate_invite_token() -> str:
    return secrets.token_urlsafe(24)


def generate_invite_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


def invite_expires_at() -> datetime:
    settings = get_settings()
    return datetime.now(UTC) + timedelta(minutes=settings.invite_expiration_minutes)


def build_join_link(token: str) -> str:
    settings = get_settings()
    base = settings.frontend_base_url.rstrip("/")
    return f"{base}/join/{token}"
