"""add PostgreSQL pgvector storage

Revision ID: 20261222_0006
Revises: 20261222_0005
Create Date: 2026-12-22

"""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision = "20261222_0006"
down_revision = "20261222_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column(
        "document_chunks",
        sa.Column("embedding", Vector(768), nullable=True),
    )
    op.alter_column(
        "document_chunks",
        "vector_point_id",
        existing_type=sa.String(length=64),
        nullable=True,
    )


def downgrade() -> None:
    op.drop_column("document_chunks", "embedding")