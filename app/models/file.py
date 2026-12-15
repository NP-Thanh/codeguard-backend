from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User
    from app.models.folder import Folder
    from app.models.file_version import FileVersion


class File(Base):
    __tablename__ = "files"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # S3 key của version hiện tại — được cập nhật mỗi khi có version mới
    s3_key: Mapped[str] = mapped_column(
        String(767),
        nullable=False,
        unique=True,
        index=True,
        comment="S3 key của version hiện tại: repos/{repo_id}/{folder_path}/{filename}",
    )

    file_size: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="Kích thước (bytes) của version hiện tại",
    )

    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="application/octet-stream",
    )

    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        comment="Số thứ tự version hiện tại, tăng mỗi khi update",
    )

    repository_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # NULL = file nằm ở root của repo (không trong folder nào)
    folder_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="NULL = nằm ở root repo",
    )

    uploaded_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Người upload version đầu tiên",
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
        back_populates="files",
    )

    folder: Mapped["Folder | None"] = relationship(
        "Folder",
        back_populates="files",
    )

    uploader: Mapped["User"] = relationship(
        "User",
        back_populates="uploaded_files",
        foreign_keys=[uploaded_by],
    )

    versions: Mapped[list["FileVersion"]] = relationship(
        "FileVersion",
        back_populates="file",
        order_by="FileVersion.version_number",
        cascade="all, delete-orphan",
    )
