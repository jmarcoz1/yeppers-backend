import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.core.enums import ProjectRole
from app.schemas.base import ORMModel


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None


class ProjectOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ProjectMemberOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    role: ProjectRole
    joined_at: datetime


class InviteCreate(BaseModel):
    role: ProjectRole = ProjectRole.MEMBER


class InviteOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    role: ProjectRole
    code: str
    join_link: str
    expires_at: datetime


class InviteConsume(BaseModel):
    token_or_code: str
