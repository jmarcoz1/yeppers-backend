from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.deps import CurrentUserDep, SessionDep
from app.models.entities import ProjectInvite, ProjectMember
from app.schemas.project import InviteConsume, ProjectMemberOut

router = APIRouter(prefix="/invites", tags=["invites"])


@router.post("/consume", response_model=ProjectMemberOut)
def consume_invite(payload: InviteConsume, session: SessionDep, current_user: CurrentUserDep) -> ProjectMemberOut:
    now = datetime.now(UTC)
    invite = session.exec(
        select(ProjectInvite).where(
            (ProjectInvite.token == payload.token_or_code) | (ProjectInvite.code == payload.token_or_code.upper())
        )
    ).first()
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")

    if invite.consumed_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invite already used")

    if invite.expires_at < now:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invite expired")

    existing = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == invite.project_id,
            ProjectMember.user_id == current_user.id,
        )
    ).first()
    if existing:
        invite.consumed_at = now
        invite.consumed_by_id = current_user.id
        session.add(invite)
        session.commit()
        return ProjectMemberOut.model_validate(existing)

    membership = ProjectMember(project_id=invite.project_id, user_id=current_user.id, role=invite.role)
    invite.consumed_at = now
    invite.consumed_by_id = current_user.id
    session.add(membership)
    session.add(invite)
    session.commit()
    session.refresh(membership)

    return ProjectMemberOut.model_validate(membership)
