from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User


class RepoMember(Base):
    """
    Bảng lưu quan hệ thành viên giữa User và Repository.

    status:
      - 'pending'  : đã được owner mời, chưa chấp nhận
      - 'active'   : đã chấp nhận, là thành viên chính thức
    """
    __tablename__ = "repo_members"

    __table_args__ = (
        UniqueConstraint("repository_id", "user_id", name="uq_repo_members_repo_user"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    repository_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        comment="pending | active"
    )

    invited_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="Thời điểm chấp nhận lời mời"
    )

    # Relationships
    repository: Mapped["Repository"] = relationship(
        "Repository",
        back_populates="members"
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="repo_memberships"
    )
