from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UploaderInfo(BaseModel):
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Request: xin upload URL (upload mới hoặc update)
# ---------------------------------------------------------------------------

class UploadURLRequest(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=255,
        description="Tên file sẽ upload",
    )
    content_type: str = Field(
        min_length=1,
        max_length=100,
        description="MIME type, ví dụ: text/plain, image/png",
    )
    folder_id: int | None = Field(
        default=None,
        description="ID folder đích. None = root repo.",
    )


# ---------------------------------------------------------------------------
# Response sau khi xin upload URL
# ---------------------------------------------------------------------------

class UploadURLResponse(BaseModel):
    """
    Backend trả về presigned PUT URL.

    action = 'create' : file chưa tồn tại → sẽ tạo mới.
    action = 'update' : file đã tồn tại   → sẽ tạo version mới.
    """
    upload_url: str
    s3_key: str
    expires_in: int
    method: str = "PUT"

    # Phân biệt upload mới vs update
    action: Literal["create", "update"]
    existing_file_id: int | None = Field(
        default=None,
        description="Có giá trị khi action='update'. ID của file hiện tại.",
    )
    next_version: int = Field(
        description="Version sẽ được tạo sau khi confirm. Luôn là 1 nếu action='create'.",
    )

    instructions: str = (
        "PUT file bytes thẳng lên upload_url. "
        "Header 'Content-Type' phải khớp với content_type đã khai báo. "
        "Sau khi PUT thành công (HTTP 200), gọi API confirm để ghi metadata."
    )


# ---------------------------------------------------------------------------
# Request: confirm sau khi client PUT xong
# ---------------------------------------------------------------------------

class UploadConfirmRequest(BaseModel):
    s3_key: str = Field(description="s3_key nhận được từ bước xin upload URL")
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    folder_id: int | None = Field(
        default=None,
        description="Phải khớp với folder_id đã dùng khi xin upload URL",
    )
    # Chỉ cần khi action = 'update'
    existing_file_id: int | None = Field(
        default=None,
        description="Bắt buộc khi update file đã tồn tại",
    )
    commit_message: str | None = Field(
        default=None,
        max_length=500,
        description="Mô tả thay đổi (tùy chọn, giống commit message)",
    )


# ---------------------------------------------------------------------------
# Response metadata file
# ---------------------------------------------------------------------------

class FileResponse(BaseModel):
    id: int
    filename: str
    s3_key: str
    file_size: int
    content_type: str
    current_version: int
    repository_id: int
    folder_id: int | None
    uploaded_by: int | None
    uploader: UploaderInfo | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileListResponse(BaseModel):
    id: int
    filename: str
    s3_key: str
    file_size: int
    content_type: str
    current_version: int
    repository_id: int
    folder_id: int | None
    uploaded_by: int | None
    uploader: UploaderInfo | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Response khi rename file
# ---------------------------------------------------------------------------

class FileRename(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=255,
        pattern=r'^[^/\\:*?"<>|]+$',
        description="Tên mới của file",
    )


# ---------------------------------------------------------------------------
# Response download
# ---------------------------------------------------------------------------

class FileDownloadResponse(BaseModel):
    """Presigned GET URL — client dùng để download thẳng từ S3."""
    filename: str
    content_type: str
    file_size: int
    download_url: str
    expires_in: int
    version_number: int


# ---------------------------------------------------------------------------
# Version schemas
# ---------------------------------------------------------------------------

class FileVersionResponse(BaseModel):
    id: int
    file_id: int
    version_number: int
    s3_key: str
    file_size: int
    content_type: str
    commit_message: str | None
    restored_from_version: int | None
    uploaded_by: int | None
    uploader: UploaderInfo | None
    is_current: bool
    commit_id: int | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileVersionDownloadResponse(BaseModel):
    """Presigned GET URL cho một version cụ thể."""
    filename: str
    version_number: int
    content_type: str
    file_size: int
    download_url: str
    expires_in: int


class RestoreVersionRequest(BaseModel):
    commit_message: str | None = Field(
        default=None,
        max_length=500,
        description="Mô tả lý do restore (tùy chọn). Mặc định: 'Restored to version {n}'",
    )
