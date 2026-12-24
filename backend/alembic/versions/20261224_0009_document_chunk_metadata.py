"""add tenant and extraction metadata to document chunks

Revision ID: 20261224_0009
Revises: 20261223_0008
Create Date: 2026-12-24

"""

from alembic import op
import sqlalchemy as sa


revision = "20261224_0009"
down_revision = "20261223_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_chunks",
        sa.Column("organization_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("assistant_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("token_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("page_start", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("page_end", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("section", sa.Text(), nullable=True),
    )
    op.execute(
        """
        UPDATE document_chunks
        SET organization_id = documents.organization_id,
            assistant_id = documents.assistant_id
        FROM documents
        WHERE document_chunks.document_id = documents.id
        """
    )
    with op.batch_alter_table("document_chunks") as batch_op:
        batch_op.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column("assistant_id", existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column(
            "embedding_provider",
            existing_type=sa.String(length=50),
            nullable=True,
        )
        batch_op.create_foreign_key(
            "fk_document_chunks_organization_id_organizations",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_foreign_key(
            "fk_document_chunks_assistant_id_assistants",
            "assistants",
            ["assistant_id"],
            ["id"],
            ondelete="CASCADE",
        )
    op.create_index(
        "ix_document_chunks_organization_id",
        "document_chunks",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_document_chunks_assistant_id",
        "document_chunks",
        ["assistant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_assistant_id", table_name="document_chunks")
    op.drop_index("ix_document_chunks_organization_id", table_name="document_chunks")
    op.execute(
        "UPDATE document_chunks SET embedding_provider = 'none' "
        "WHERE embedding_provider IS NULL"
    )
    with op.batch_alter_table("document_chunks") as batch_op:
        batch_op.drop_constraint(
            "fk_document_chunks_assistant_id_assistants",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_document_chunks_organization_id_organizations",
            type_="foreignkey",
        )
        batch_op.alter_column(
            "embedding_provider",
            existing_type=sa.String(length=50),
            nullable=False,
        )
        batch_op.drop_column("section")
        batch_op.drop_column("page_end")
        batch_op.drop_column("page_start")
        batch_op.drop_column("token_count")
        batch_op.drop_column("assistant_id")
        batch_op.drop_column("organization_id")
