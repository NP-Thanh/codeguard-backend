from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repo_member import RepoMember
    from app.models.folder import Folder
    from app.models.file import File
    from app.models.commit import Commit


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    is_private: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0"
    )

    owner_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    # Relationship để tiện truy cập owner
    owner: Mapped["User"] = relationship("User", back_populates="repositories")  # noqa: F821
    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="repository",
        cascade="all, delete-orphan",
    )  # noqa: F821

    folders: Mapped[list["Folder"]] = relationship(
        "Folder",
        back_populates="repository",
        cascade="all, delete-orphan",
    )  # noqa: F821
    members: Mapped[list["RepoMember"]] = relationship(
        "RepoMember",
        back_populates="repository",
        cascade="all, delete-orphan"
    )
    commits: Mapped[list["Commit"]] = relationship(
        "Commit",
        back_populates="repository",
        cascade="all, delete-orphan",
    )  # noqa: F821

    @property
    def member_count(self) -> int:
        """Số thành viên đã active (không tính owner)."""
        return sum(1 for m in self.members if m.status == "active")
