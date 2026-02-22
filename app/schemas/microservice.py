import uuid
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.base import ORMModel


class MicroserviceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    staging_base_url: HttpUrl | None = None
    staging_headers: dict[str, str] | None = None


class MicroserviceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    staging_base_url: HttpUrl | None = None
    staging_headers: dict[str, str] | None = None


class MicroserviceOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    staging_base_url: str | None
    staging_headers: dict[str, str] | None
    tag_descriptions: dict[str, str] | None
    created_at: datetime
    updated_at: datetime


class OpenApiImportRequest(BaseModel):
    document: str = Field(min_length=1)


class OpenApiImportItem(BaseModel):
    method: str
    path: str
    action: str
    status: str
    warning: str | None = None
    tags: list[str] | None = None
    summary: str | None = None


class OpenApiImportResult(BaseModel):
    created_count: int
    updated_count: int
    unchanged_count: int
    warnings: list[str]
    items: list[OpenApiImportItem]
