from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.deps import SessionDep, validate_refresh_token
from app.core.security import create_access_token, create_refresh_token, hash_password, verify_password
from app.models.entities import SessionToken, User
from app.schemas.auth import LogoutRequest, RefreshRequest, TokenPair, UserCreate, UserLogin, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_tokens(session: SessionDep, user: User) -> TokenPair:
    access_token = create_access_token(str(user.id))
    refresh_token, refresh_jti, expires_at = create_refresh_token(str(user.id))
    session.add(SessionToken(user_id=user.id, refresh_jti=refresh_jti, expires_at=expires_at))
    session.commit()

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, session: SessionDep) -> TokenPair:
    exists = session.exec(select(User).where(User.email == payload.email.lower())).first()
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
    )
    session.add(user)
    session.flush()
    return _issue_tokens(session, user)


@router.post("/login", response_model=TokenPair)
def login(payload: UserLogin, session: SessionDep) -> TokenPair:
    user = session.exec(select(User).where(User.email == payload.email.lower())).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    return _issue_tokens(session, user)


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, session: SessionDep) -> TokenPair:
    user, session_token, _ = validate_refresh_token(session, payload.refresh_token)
    session_token.revoked_at = datetime.now(UTC)
    session.add(session_token)
    session.commit()
    session.refresh(user)
    return _issue_tokens(session, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, session: SessionDep) -> None:
    _, session_token, _ = validate_refresh_token(session, payload.refresh_token)
    session_token.revoked_at = datetime.now(UTC)
    session.add(session_token)
    session.commit()
