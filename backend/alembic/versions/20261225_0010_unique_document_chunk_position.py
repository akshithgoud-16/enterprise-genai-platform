"""prevent duplicate positions within a document

Revision ID: 20261225_0010
Revises: 20261224_0009
Create Date: 2026-12-25

"""

from alembic import op


revision = "20261225_0010"
down_revision = "20261224_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_document_chunks_document_id_chunk_index",
        "document_chunks",
        ["document_id", "chunk_index"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_document_chunks_document_id_chunk_index",
        "document_chunks",
        type_="unique",
    )
