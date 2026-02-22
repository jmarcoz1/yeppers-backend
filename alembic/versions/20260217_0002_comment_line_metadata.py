"""add line metadata to comments

Revision ID: 20260217_0002
Revises: 20260217_0001
Create Date: 2026-02-17 00:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260217_0002"
down_revision: Union[str, None] = "20260217_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "comments",
        sa.Column("target", sa.String(), nullable=False, server_default="general"),
    )
    op.add_column("comments", sa.Column("line_start", sa.Integer(), nullable=True))
    op.add_column("comments", sa.Column("line_end", sa.Integer(), nullable=True))
    op.add_column("comments", sa.Column("dto_format", sa.String(), nullable=True))

    op.alter_column("comments", "target", server_default=None)


def downgrade() -> None:
    op.drop_column("comments", "dto_format")
    op.drop_column("comments", "line_end")
    op.drop_column("comments", "line_start")
    op.drop_column("comments", "target")
