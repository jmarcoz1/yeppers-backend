import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.enums import DtoFormat
from app.schemas.base import ORMModel


class CommentCreate(BaseModel):
    body: str = Field(min_length=1)
    requires_review: bool = False
    target: Literal["general", "dto"] = "general"
    line_start: int | None = None
    line_end: int | None = None
    dto_format: DtoFormat | None = None


class CommentReply(BaseModel):
    body: str = Field(min_length=1)
    requires_review: bool = False


class CommentOut(ORMModel):
    id: uuid.UUID
    endpoint_id: uuid.UUID
    user_id: uuid.UUID
    parent_comment_id: uuid.UUID | None
    body: str
    requires_review: bool
    target: str
    line_start: int | None
    line_end: int | None
    dto_format: DtoFormat | None
    resolved_at: datetime | None
    resolved_by_id: uuid.UUID | None
    created_at: datetime
