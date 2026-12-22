from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.database import Base

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.organization import Organization


class Assistant(Base):
    __tablename__ = "assistants"
    __table_args__ = (UniqueConstraint("organization_id", name="uq_assistants_organization_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    welcome_message: Mapped[str] = mapped_column(String(500), nullable=False)
    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )

    organization: Mapped["Organization"] = relationship(back_populates="assistant")
    documents: Mapped[list["Document"]] = relationship(back_populates="assistant")