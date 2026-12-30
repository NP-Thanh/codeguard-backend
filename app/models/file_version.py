from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.file import File
    from app.models.user import User
    from app.models.commit import Commit


class FileVersion(Base):
    """
    Mỗi lần upload mới hoặc update một file → tạo một FileVersion.

    version_number          : bắt đầu từ 1, tăng dần mỗi lần update/restore.
    s3_key                  : S3 key của version này. Với restore thì trùng
                              s3_key với version gốc — do đó KHÔNG còn UNIQUE.
    restored_from_version   : nếu đây là version được tạo bằng restore, lưu
                              version_number gốc để hiển thị trong lịch sử.
    commit_message          : optional, giống commit message khi push code.
    is_current              : True nếu đây là version mới nhất.
    """
    __tablename__ = "file_versions"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    file_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Trỏ về file gốc trong bảng files",
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Số thứ tự version, bắt đầu từ 1",
    )

    s3_key: Mapped[str] = mapped_column(
        String(767),
        nullable=False,
        index=True,
        comment="S3 key của version này — có thể trùng khi restore",
    )

    file_size: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="Kích thước (bytes) của version này",
    )

    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="application/octet-stream",
    )

    commit_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Mô tả thay đổi, tùy chọn",
    )

    restored_from_version: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Nếu là restore, lưu version_number gốc được restore về",
    )

    uploaded_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    is_current: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default="0",
        comment="True nếu đây là version hiện tại của file",
    )

    commit_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commits.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Commit mà version này thuộc về (một lần upload/restore)",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    # --- Relationships ---
    file: Mapped["File"] = relationship(
        "File",
        back_populates="versions",
    )

    uploader: Mapped["User"] = relationship(
        "User",
        back_populates="file_versions",
        foreign_keys=[uploaded_by],
    )

    commit: Mapped["Commit | None"] = relationship(
        "Commit",
        back_populates="file_versions",
    )
