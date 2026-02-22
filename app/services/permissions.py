import uuid

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.enums import ProjectRole
from app.models.entities import Microservice, ProjectMember

ROLE_WEIGHT = {
    ProjectRole.MEMBER: 1,
    ProjectRole.ADMIN: 2,
    ProjectRole.OWNER: 3,
}


def get_project_member(session: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember | None:
    stmt = select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id,
    )
    return session.exec(stmt).first()


def require_project_role(
    session: Session,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    minimum_role: ProjectRole = ProjectRole.MEMBER,
) -> ProjectMember:
    membership = get_project_member(session, project_id, user_id)
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a project member")

    if ROLE_WEIGHT[membership.role] < ROLE_WEIGHT[minimum_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient project role")

    return membership


def require_microservice_access(
    session: Session,
    microservice_id: uuid.UUID,
    user_id: uuid.UUID,
    minimum_role: ProjectRole = ProjectRole.MEMBER,
) -> Microservice:
    microservice = session.get(Microservice, microservice_id)
    if not microservice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice not found")

    require_project_role(session, microservice.project_id, user_id, minimum_role)
    return microservice
