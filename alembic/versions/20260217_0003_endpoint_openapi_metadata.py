"""add openapi metadata to endpoints and microservices

Revision ID: 20260217_0003
Revises: 20260217_0002
Create Date: 2026-02-17 01:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260217_0003"
down_revision: Union[str, None] = "20260217_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("endpoints", sa.Column("tags", sa.JSON(), nullable=True))
    op.add_column("endpoints", sa.Column("summary", sa.String(), nullable=True))
    op.add_column("endpoints", sa.Column("description", sa.String(), nullable=True))
    op.add_column("endpoints", sa.Column("operation_id", sa.String(), nullable=True))
    op.add_column("microservices", sa.Column("tag_descriptions", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("microservices", "tag_descriptions")
    op.drop_column("endpoints", "operation_id")
    op.drop_column("endpoints", "description")
    op.drop_column("endpoints", "summary")
    op.drop_column("endpoints", "tags")
