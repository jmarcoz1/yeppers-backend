from app.core.security import hash_password, verify_password


def test_hash_and_verify_long_password_over_72_bytes() -> None:
    long_password = "A" * 120 + "!with-suffix"

    hashed = hash_password(long_password)

    assert hashed
    assert verify_password(long_password, hashed) is True


def test_verify_password_rejects_wrong_value() -> None:
    hashed = hash_password("correct-password")
    assert verify_password("wrong-password", hashed) is False
