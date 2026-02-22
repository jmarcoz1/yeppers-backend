from datetime import UTC, datetime

from app.services.invites import build_join_link, generate_invite_code, generate_invite_token, invite_expires_at


def test_invite_generation() -> None:
    token = generate_invite_token()
    code = generate_invite_code()
    expires_at = invite_expires_at()

    assert len(token) >= 16
    assert len(code) == 8
    assert expires_at > datetime.now(UTC)


def test_join_link_contains_token() -> None:
    token = "abc123"
    link = build_join_link(token)

    assert token in link
    assert link.startswith("http")
