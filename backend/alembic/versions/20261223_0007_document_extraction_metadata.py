"""store document extraction metadata

Revision ID: 20261223_0007
Revises: 20261222_0005
Create Date: 2026-12-23

"""

from alembic import op
import sqlalchemy as sa


revision = "20261223_0007"
down_revision = "20261222_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("extraction_metadata", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("documents", "extraction_metadata")
