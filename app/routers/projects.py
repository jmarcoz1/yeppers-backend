import uuid

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.deps import CurrentUserDep, SessionDep
from app.core.enums import ProjectRole
from app.models.entities import Project, ProjectInvite, ProjectMember
from app.schemas.project import InviteCreate, InviteOut, ProjectCreate, ProjectMemberOut, ProjectOut
from app.services.invites import build_join_link, generate_invite_code, generate_invite_token, invite_expires_at
from app.services.permissions import require_project_role

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: SessionDep, current_user: CurrentUserDep) -> ProjectOut:
    project = Project(name=payload.name, description=payload.description, created_by_id=current_user.id)
    session.add(project)
    session.flush()

    membership = ProjectMember(project_id=project.id, user_id=current_user.id, role=ProjectRole.OWNER)
    session.add(membership)
    session.commit()
    session.refresh(project)

    return ProjectOut.model_validate(project)


@router.get("", response_model=list[ProjectOut])
def list_projects(session: SessionDep, current_user: CurrentUserDep) -> list[ProjectOut]:
    stmt = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == current_user.id)
        .order_by(Project.created_at.desc())
    )
    return [ProjectOut.model_validate(row) for row in session.exec(stmt).all()]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> ProjectOut:
    require_project_role(session, project_id, current_user.id)
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return ProjectOut.model_validate(project)


@router.get("/{project_id}/members", response_model=list[ProjectMemberOut])
def list_members(project_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> list[ProjectMemberOut]:
    require_project_role(session, project_id, current_user.id)
    stmt = select(ProjectMember).where(ProjectMember.project_id == project_id)
    return [ProjectMemberOut.model_validate(row) for row in session.exec(stmt).all()]


@router.post("/{project_id}/invites", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
def create_invite(
    project_id: uuid.UUID,
    payload: InviteCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> InviteOut:
    require_project_role(session, project_id, current_user.id, minimum_role=ProjectRole.ADMIN)

    for _ in range(5):
        token = generate_invite_token()
        code = generate_invite_code()
        token_exists = session.exec(select(ProjectInvite).where(ProjectInvite.token == token)).first()
        code_exists = session.exec(select(ProjectInvite).where(ProjectInvite.code == code)).first()
        if not token_exists and not code_exists:
            break
    else:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate unique invite")

    invite = ProjectInvite(
        project_id=project_id,
        created_by_id=current_user.id,
        role=payload.role,
        token=token,
        code=code,
        expires_at=invite_expires_at(),
    )
    session.add(invite)
    session.commit()
    session.refresh(invite)

    return InviteOut(
        id=invite.id,
        project_id=invite.project_id,
        role=invite.role,
        code=invite.code,
        join_link=build_join_link(invite.token),
        expires_at=invite.expires_at,
    )
