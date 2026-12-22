from sqlalchemy import String
from sqlalchemy.orm import relationship
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.organization import Organization


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped["Organization | None"] = relationship(
        back_populates="user",
        uselist=False,
    )