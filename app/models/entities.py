import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column, Enum as SAEnum, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.enums import CompletionState, EndpointStatus, NotificationType, ProjectRole


def _enum_values(enum_cls: type) -> list[str]:
    return [item.value for item in enum_cls]  # type: ignore[attr-defined]


class Timestamped(SQLModel):
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    email: str = Field(index=True, unique=True)
    hashed_password: str
    full_name: str | None = None
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class SessionToken(SQLModel, table=True):
    __tablename__ = "sessions"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", nullable=False, index=True)
    refresh_jti: str = Field(index=True)
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class Project(Timestamped, table=True):
    __tablename__ = "projects"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(index=True)
    description: str | None = None
    created_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)


class ProjectMember(SQLModel, table=True):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    project_id: uuid.UUID = Field(foreign_key="projects.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)
    role: ProjectRole = Field(
        default=ProjectRole.MEMBER,
        sa_column=Column(
            SAEnum(
                ProjectRole,
                name="projectrole",
                values_callable=_enum_values,
            ),
            nullable=False,
        ),
    )
    joined_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class ProjectInvite(SQLModel, table=True):
    __tablename__ = "project_invites"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    project_id: uuid.UUID = Field(foreign_key="projects.id", index=True, nullable=False)
    created_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)
    role: ProjectRole = Field(
        default=ProjectRole.MEMBER,
        sa_column=Column(
            SAEnum(
                ProjectRole,
                name="projectrole",
                values_callable=_enum_values,
            ),
            nullable=False,
        ),
    )

    token: str = Field(index=True, unique=True)
    code: str = Field(index=True, unique=True)
    expires_at: datetime
    consumed_at: datetime | None = None
    consumed_by_id: uuid.UUID | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class Microservice(Timestamped, table=True):
    __tablename__ = "microservices"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    project_id: uuid.UUID = Field(foreign_key="projects.id", index=True, nullable=False)
    name: str = Field(index=True)
    description: str | None = None
    staging_base_url: str | None = None
    staging_headers: dict[str, str] | None = Field(default=None, sa_column=Column(JSON))
    tag_descriptions: dict[str, str] | None = Field(default=None, sa_column=Column(JSON))


class Endpoint(Timestamped, table=True):
    __tablename__ = "endpoints"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    microservice_id: uuid.UUID = Field(foreign_key="microservices.id", index=True, nullable=False)
    created_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)
    assignee_id: uuid.UUID | None = Field(default=None, foreign_key="users.id", index=True)

    method: str = Field(default="GET")
    path: str
    status: EndpointStatus = Field(
        default=EndpointStatus.PENDING,
        sa_column=Column(
            SAEnum(
                EndpointStatus,
                name="endpointstatus",
                values_callable=_enum_values,
            ),
            nullable=False,
            index=True,
        ),
    )
    current_version_id: uuid.UUID | None = Field(default=None, foreign_key="endpoint_versions.id")
    revision: int = Field(default=1, nullable=False)

    mock_token: str = Field(index=True, unique=True)
    current_dto: Any | None = Field(default=None, sa_column=Column(JSON))
    current_schema: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))

    tags: list[str] | None = Field(default=None, sa_column=Column(JSON))
    summary: str | None = None
    description: str | None = None
    operation_id: str | None = None


class EndpointVersion(SQLModel, table=True):
    __tablename__ = "endpoint_versions"
    __table_args__ = (UniqueConstraint("endpoint_id", "version_number", name="uq_endpoint_version"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", index=True, nullable=False)
    version_number: int = Field(nullable=False)

    path: str
    dto_content: Any = Field(sa_column=Column(JSON))
    dto_schema: dict[str, Any] = Field(sa_column=Column(JSON))

    created_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class EndpointCompletion(SQLModel, table=True):
    __tablename__ = "endpoint_completions"
    __table_args__ = (UniqueConstraint("endpoint_id", "user_id", name="uq_endpoint_completion"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)

    state: CompletionState = Field(
        default=CompletionState.DONE,
        sa_column=Column(
            SAEnum(
                CompletionState,
                name="completionstate",
                values_callable=_enum_values,
            ),
            nullable=False,
        ),
    )
    version_id: uuid.UUID | None = Field(default=None, foreign_key="endpoint_versions.id")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class EndpointAttachment(SQLModel, table=True):
    __tablename__ = "endpoint_attachments"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", nullable=False, index=True)
    uploaded_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)

    storage_key: str
    original_name: str
    mime_type: str
    size_bytes: int

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class Comment(SQLModel, table=True):
    __tablename__ = "comments"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)

    parent_comment_id: uuid.UUID | None = Field(default=None, foreign_key="comments.id", index=True)
    body: str
    requires_review: bool = Field(default=False)
    target: str = Field(default="general")
    line_start: int | None = None
    line_end: int | None = None
    dto_format: str | None = None

    resolved_at: datetime | None = None
    resolved_by_id: uuid.UUID | None = Field(default=None, foreign_key="users.id")

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)
    type: NotificationType = Field(
        sa_column=Column(
            SAEnum(
                NotificationType,
                name="notificationtype",
                values_callable=_enum_values,
            ),
            nullable=False,
            index=True,
        )
    )

    title: str
    body: str
    data: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))

    read_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class ContractCheckRun(SQLModel, table=True):
    __tablename__ = "contract_check_runs"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", index=True, nullable=False)
    executed_by_id: uuid.UUID = Field(foreign_key="users.id", nullable=False)

    requested_url: str
    request_headers: dict[str, str] | None = Field(default=None, sa_column=Column(JSON))
    passed: bool = Field(default=False)
    status_code: int | None = None
    response_excerpt: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    mismatches: list[dict[str, Any]] | None = Field(default=None, sa_column=Column(JSON))

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)


class EndpointPresence(SQLModel, table=True):
    __tablename__ = "endpoint_presence"
    __table_args__ = (UniqueConstraint("endpoint_id", "user_id", name="uq_endpoint_presence"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    endpoint_id: uuid.UUID = Field(foreign_key="endpoints.id", index=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)
    editing_field: str | None = None
    last_seen: datetime = Field(default_factory=lambda: datetime.now(UTC), nullable=False)
