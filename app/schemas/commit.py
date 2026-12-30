from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuthorInfo(BaseModel):
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class CommitInfo(BaseModel):
    """Tóm tắt một commit — dùng cho danh sách và sau khi restore."""
    id: int
    repository_id: int
    message: str | None
    author: AuthorInfo | None
    files_changed: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommitFileVersion(BaseModel):
    """Một file trong chi tiết commit."""
    file_id: int
    filename: str
    folder_id: int | None
    version_number: int
    file_size: int
    content_type: str
    is_current: bool
    restored_from_version: int | None

    model_config = ConfigDict(from_attributes=True)


class CommitDetailResponse(CommitInfo):
    versions: list[CommitFileVersion] = []


class RestoreCommitRequest(BaseModel):
    commit_message: str | None = Field(
        default=None,
        max_length=500,
        description="Thông điệp cho commit khôi phục (tùy chọn)",
    )


class RestoreCommitResult(BaseModel):
    """Kết quả khôi phục cả repo về một commit cũ."""
    commit: CommitInfo
    restored_files: int
    skipped_files: int = Field(
        default=0,
        description="Số file trong snapshot đã bị xóa vĩnh viễn nên không khôi phục được",
    )
