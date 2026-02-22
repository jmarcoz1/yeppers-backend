"""initial schema

Revision ID: 20260217_0001
Revises: 
Create Date: 2026-02-17 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260217_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


project_role_enum = sa.Enum("owner", "admin", "member", name="projectrole")
endpoint_status_enum = sa.Enum("pending", "in_progress", "completed", name="endpointstatus")
completion_state_enum = sa.Enum("done", "stale", name="completionstate")
notification_type_enum = sa.Enum(
    "assignment",
    "revisit_required",
    "review_required",
    "review_resolved",
    "invite",
    "contract_failed",
    name="notificationtype",
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=False)

    op.create_table(
        "projects",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_projects_name"), "projects", ["name"], unique=False)

    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("refresh_jti", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sessions_refresh_jti"), "sessions", ["refresh_jti"], unique=False)
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False)

    op.create_table(
        "project_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", project_role_enum, nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_member"),
    )
    op.create_index(op.f("ix_project_members_project_id"), "project_members", ["project_id"], unique=False)
    op.create_index(op.f("ix_project_members_user_id"), "project_members", ["user_id"], unique=False)

    op.create_table(
        "project_invites",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("role", project_role_enum, nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["consumed_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("token"),
    )
    op.create_index(op.f("ix_project_invites_code"), "project_invites", ["code"], unique=False)
    op.create_index(op.f("ix_project_invites_project_id"), "project_invites", ["project_id"], unique=False)
    op.create_index(op.f("ix_project_invites_token"), "project_invites", ["token"], unique=False)

    op.create_table(
        "microservices",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("staging_base_url", sa.String(), nullable=True),
        sa.Column("staging_headers", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_microservices_name"), "microservices", ["name"], unique=False)
    op.create_index(op.f("ix_microservices_project_id"), "microservices", ["project_id"], unique=False)

    op.create_table(
        "endpoints",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("microservice_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), nullable=True),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("status", endpoint_status_enum, nullable=False),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("mock_token", sa.String(), nullable=False),
        sa.Column("current_dto", sa.JSON(), nullable=True),
        sa.Column("current_schema", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["microservice_id"], ["microservices.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mock_token"),
    )
    op.create_index(op.f("ix_endpoints_assignee_id"), "endpoints", ["assignee_id"], unique=False)
    op.create_index(op.f("ix_endpoints_microservice_id"), "endpoints", ["microservice_id"], unique=False)
    op.create_index(op.f("ix_endpoints_mock_token"), "endpoints", ["mock_token"], unique=False)
    op.create_index(op.f("ix_endpoints_status"), "endpoints", ["status"], unique=False)

    op.create_table(
        "endpoint_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("dto_content", sa.JSON(), nullable=False),
        sa.Column("dto_schema", sa.JSON(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint_id", "version_number", name="uq_endpoint_version"),
    )
    op.create_index(op.f("ix_endpoint_versions_endpoint_id"), "endpoint_versions", ["endpoint_id"], unique=False)

    op.create_foreign_key(
        "fk_endpoints_current_version_id",
        "endpoints",
        "endpoint_versions",
        ["current_version_id"],
        ["id"],
    )

    op.create_table(
        "endpoint_completions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("state", completion_state_enum, nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["version_id"], ["endpoint_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint_id", "user_id", name="uq_endpoint_completion"),
    )
    op.create_index(op.f("ix_endpoint_completions_endpoint_id"), "endpoint_completions", ["endpoint_id"], unique=False)
    op.create_index(op.f("ix_endpoint_completions_user_id"), "endpoint_completions", ["user_id"], unique=False)

    op.create_table(
        "endpoint_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("original_name", sa.String(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_endpoint_attachments_endpoint_id"), "endpoint_attachments", ["endpoint_id"], unique=False)

    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("parent_comment_id", sa.Uuid(), nullable=True),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.ForeignKeyConstraint(["parent_comment_id"], ["comments.id"]),
        sa.ForeignKeyConstraint(["resolved_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_comments_endpoint_id"), "comments", ["endpoint_id"], unique=False)
    op.create_index(op.f("ix_comments_parent_comment_id"), "comments", ["parent_comment_id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("type", notification_type_enum, nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notifications_type"), "notifications", ["type"], unique=False)
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)

    op.create_table(
        "contract_check_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("executed_by_id", sa.Uuid(), nullable=False),
        sa.Column("requested_url", sa.String(), nullable=False),
        sa.Column("request_headers", sa.JSON(), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("response_excerpt", sa.JSON(), nullable=True),
        sa.Column("mismatches", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.ForeignKeyConstraint(["executed_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_contract_check_runs_endpoint_id"), "contract_check_runs", ["endpoint_id"], unique=False)

    op.create_table(
        "endpoint_presence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("editing_field", sa.String(), nullable=True),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["endpoint_id"], ["endpoints.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint_id", "user_id", name="uq_endpoint_presence"),
    )
    op.create_index(op.f("ix_endpoint_presence_endpoint_id"), "endpoint_presence", ["endpoint_id"], unique=False)
    op.create_index(op.f("ix_endpoint_presence_user_id"), "endpoint_presence", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_endpoint_presence_user_id"), table_name="endpoint_presence")
    op.drop_index(op.f("ix_endpoint_presence_endpoint_id"), table_name="endpoint_presence")
    op.drop_table("endpoint_presence")

    op.drop_index(op.f("ix_contract_check_runs_endpoint_id"), table_name="contract_check_runs")
    op.drop_table("contract_check_runs")

    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_type"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_comments_parent_comment_id"), table_name="comments")
    op.drop_index(op.f("ix_comments_endpoint_id"), table_name="comments")
    op.drop_table("comments")

    op.drop_index(op.f("ix_endpoint_attachments_endpoint_id"), table_name="endpoint_attachments")
    op.drop_table("endpoint_attachments")

    op.drop_index(op.f("ix_endpoint_completions_user_id"), table_name="endpoint_completions")
    op.drop_index(op.f("ix_endpoint_completions_endpoint_id"), table_name="endpoint_completions")
    op.drop_table("endpoint_completions")

    op.drop_constraint("fk_endpoints_current_version_id", "endpoints", type_="foreignkey")

    op.drop_index(op.f("ix_endpoint_versions_endpoint_id"), table_name="endpoint_versions")
    op.drop_table("endpoint_versions")

    op.drop_index(op.f("ix_endpoints_status"), table_name="endpoints")
    op.drop_index(op.f("ix_endpoints_mock_token"), table_name="endpoints")
    op.drop_index(op.f("ix_endpoints_microservice_id"), table_name="endpoints")
    op.drop_index(op.f("ix_endpoints_assignee_id"), table_name="endpoints")
    op.drop_table("endpoints")

    op.drop_index(op.f("ix_microservices_project_id"), table_name="microservices")
    op.drop_index(op.f("ix_microservices_name"), table_name="microservices")
    op.drop_table("microservices")

    op.drop_index(op.f("ix_project_invites_token"), table_name="project_invites")
    op.drop_index(op.f("ix_project_invites_project_id"), table_name="project_invites")
    op.drop_index(op.f("ix_project_invites_code"), table_name="project_invites")
    op.drop_table("project_invites")

    op.drop_index(op.f("ix_project_members_user_id"), table_name="project_members")
    op.drop_index(op.f("ix_project_members_project_id"), table_name="project_members")
    op.drop_table("project_members")

    op.drop_index(op.f("ix_sessions_user_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_refresh_jti"), table_name="sessions")
    op.drop_table("sessions")

    op.drop_index(op.f("ix_projects_name"), table_name="projects")
    op.drop_table("projects")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
