from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User
    from app.models.file import File


class Folder(Base):
    """
    Thư mục trong một repository.

    Cấu trúc self-referential: mỗi folder có thể có parent_id trỏ
    về folder cha. Nếu parent_id = None thì là thư mục gốc (root).

    path  : đường dẫn đầy đủ từ gốc, ví dụ "src/utils"
            — được tính toán và lưu cache khi tạo/đổi tên để tránh
              đệ quy mỗi lần query. Unique trong phạm vi một repo.
    """
    __tablename__ = "folders"

    __table_args__ = (
        # Mỗi repo không được có hai folder cùng path
        UniqueConstraint("repository_id", "path", name="uq_folders_repo_path"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Tên thư mục (chỉ phần cuối, không chứa '/')",
    )

    path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        index=True,
        comment="Đường dẫn đầy đủ từ gốc repo, ví dụ 'src/utils'",
    )

    repository_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="NULL nghĩa là thư mục gốc của repo",
    )

    created_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # --- Relationships ---
    repository: Mapped["Repository"] = relationship(
        "Repository",
        back_populates="folders",
    )

    creator: Mapped["User"] = relationship(
        "User",
        back_populates="created_folders",
        foreign_keys=[created_by],
    )

    # Self-referential
    parent: Mapped["Folder | None"] = relationship(
        "Folder",
        back_populates="children",
        remote_side="Folder.id",
        foreign_keys=[parent_id],
    )
    children: Mapped[list["Folder"]] = relationship(
        "Folder",
        back_populates="parent",
        foreign_keys=[parent_id],
        cascade="all, delete-orphan",
    )

    files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="folder",
        cascade="all, delete-orphan",
    )
