"""add user names and enforce account relationships

Revision ID: 20261222_0005
Revises: 20260806_0004
Create Date: 2026-12-22

"""

from alembic import op
import sqlalchemy as sa


revision = "20261222_0005"
down_revision = "20260806_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("name", sa.String(length=150), nullable=True))
    op.create_unique_constraint(
        "uq_assistants_organization_id",
        "assistants",
        ["organization_id"],
    )
    op.alter_column(
        "documents",
        "status",
        existing_type=sa.String(length=20),
        server_default="pending_ingestion",
    )


def downgrade() -> None:
    op.alter_column(
        "documents",
        "status",
        existing_type=sa.String(length=20),
        server_default="queued",
    )
    op.drop_constraint("uq_assistants_organization_id", "assistants", type_="unique")
    op.drop_column("users", "name")