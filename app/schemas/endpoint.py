import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.enums import CompletionState, DtoFormat, EndpointStatus
from app.schemas.base import ORMModel


class EndpointCreate(BaseModel):
    method: str = Field(default="GET", min_length=3, max_length=12)
    path: str = Field(min_length=1, max_length=255)
    assignee_id: uuid.UUID | None = None
    summary: str | None = None
    description: str | None = None


class EndpointUpdate(BaseModel):
    method: str | None = Field(default=None, min_length=3, max_length=12)
    path: str | None = Field(default=None, min_length=1, max_length=255)
    status: EndpointStatus | None = None
    assignee_id: uuid.UUID | None = None
    expected_revision: int | None = None


class EndpointOut(ORMModel):
    id: uuid.UUID
    microservice_id: uuid.UUID
    created_by_id: uuid.UUID
    assignee_id: uuid.UUID | None
    method: str
    path: str
    status: EndpointStatus
    current_version_id: uuid.UUID | None
    revision: int
    mock_token: str
    current_dto: Any | None
    current_schema: dict[str, Any] | None
    tags: list[str] | None
    summary: str | None
    description: str | None
    operation_id: str | None
    created_at: datetime
    updated_at: datetime


class DtoUpdateRequest(BaseModel):
    format: DtoFormat
    content: str
    create_new_version: bool = False
    expected_revision: int | None = None


class EndpointVersionOut(ORMModel):
    id: uuid.UUID
    endpoint_id: uuid.UUID
    version_number: int
    path: str
    dto_content: Any
    dto_schema: dict[str, Any]
    created_by_id: uuid.UUID
    created_at: datetime


class CompletionOut(ORMModel):
    id: uuid.UUID
    endpoint_id: uuid.UUID
    user_id: uuid.UUID
    state: CompletionState
    version_id: uuid.UUID | None
    updated_at: datetime


class CompleteRequest(BaseModel):
    staging_url_override: str | None = None


class ContractCheckRequest(BaseModel):
    staging_url_override: str | None = None


class ContractCheckOut(ORMModel):
    id: uuid.UUID
    endpoint_id: uuid.UUID
    passed: bool
    status_code: int | None
    requested_url: str
    mismatches: list[dict[str, Any]] | None
    created_at: datetime


class TypeScriptExportOut(BaseModel):
    kind: str
    output: str


class EndpointAttachmentOut(ORMModel):
    id: uuid.UUID
    endpoint_id: uuid.UUID
    uploaded_by_id: uuid.UUID
    original_name: str
    mime_type: str
    size_bytes: int
    created_at: datetime


class WorkItemOut(BaseModel):
    endpoint_id: uuid.UUID
    microservice_id: uuid.UUID
    project_id: uuid.UUID
    path: str
    method: str
    status: EndpointStatus
    reason: str
