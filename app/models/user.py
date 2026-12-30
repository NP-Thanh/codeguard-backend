from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.repo_member import RepoMember
    from app.models.folder import Folder
    from app.models.file import File
    from app.models.file_version import FileVersion


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    full_name: Mapped[str] = mapped_column(
            String(255),
            nullable=False
        )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="user",
        server_default="user"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1"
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

    repositories: Mapped[list["Repository"]] = relationship(
        "Repository",
        back_populates="owner",
        cascade="all, delete-orphan"
    )
    uploaded_files: Mapped[list["File"]] = relationship(
        "File",
        back_populates="uploader",
        foreign_keys="File.uploaded_by",
    )  # noqa: F821

    created_folders: Mapped[list["Folder"]] = relationship(
        "Folder",
        back_populates="creator",
        foreign_keys="Folder.created_by",
    )  # noqa: F821

    file_versions: Mapped[list["FileVersion"]] = relationship(
        "FileVersion",
        back_populates="uploader",
        foreign_keys="FileVersion.uploaded_by",
    )  # noqa: F821
    repo_memberships: Mapped[list["RepoMember"]] = relationship(
        "RepoMember",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    commits: Mapped[list["Commit"]] = relationship(
        "Commit",
        back_populates="author",
        foreign_keys="Commit.author_id",
    )  # noqa: F821