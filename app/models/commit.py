from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User
    from app.models.file_version import FileVersion


class Commit(Base):
    """
    Một "lần thay đổi" của repository — tương tự commit của Git/GitHub.

    Mỗi lần upload confirm (create/update nhiều file) hoặc restore
    (per-file hoặc cả commit) sẽ tạo một Commit và gán các FileVersion
    phát sinh vào Commit đó. Nhờ đó có thể:
      - Liệt kê lịch sử thay đổi của repo ở cấp macro (như trang commits).
      - Restore toàn repo về trạng thái của một commit cũ.
    """
    __tablename__ = "commits"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    repository_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    author_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Commit message — mô tả lần thay đổi này",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        index=True,
    )

    # --- Relationships ---

    repository: Mapped["Repository"] = relationship(
        "Repository",
        back_populates="commits",
    )

    author: Mapped["User | None"] = relationship(
        "User",
        back_populates="commits",
        foreign_keys=[author_id],
    )

    file_versions: Mapped[list["FileVersion"]] = relationship(
        "FileVersion",
        back_populates="commit",
        cascade="all, delete-orphan",
    )

    @property
    def files_changed(self) -> int:
        """Số file bị thay đổi trong commit này (distinct theo file)."""
        return len({v.file_id for v in self.file_versions})
