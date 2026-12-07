from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UploaderInfo(BaseModel):
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Request body khi xin upload URL
# ---------------------------------------------------------------------------

class UploadURLRequest(BaseModel):
    filename: str = Field(
        min_length=1,
        max_length=255,
        description="Tên file sẽ upload"
    )
    content_type: str = Field(
        min_length=1,
        max_length=100,
        description="MIME type, ví dụ: text/plain, image/png"
    )


# ---------------------------------------------------------------------------
# Response sau khi xin upload URL thành công
# ---------------------------------------------------------------------------

class UploadURLResponse(BaseModel):
    """
    Backend trả về URL này, client dùng để PUT file thẳng lên S3.
    URL hết hạn sau expires_in giây — sau đó không dùng được nữa.
    """
    upload_url: str
    s3_key: str
    expires_in: int
    method: str = "PUT"
    instructions: str = (
        "PUT file bytes thẳng lên upload_url. "
        "Header 'Content-Type' phải khớp với content_type đã khai báo. "
        "Sau khi PUT thành công (HTTP 200), gọi API confirm để ghi metadata."
    )


# ---------------------------------------------------------------------------
# Request body để confirm sau khi client PUT xong
# ---------------------------------------------------------------------------

class UploadConfirmRequest(BaseModel):
    s3_key: str = Field(description="s3_key nhận được từ bước xin upload URL")
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)


# ---------------------------------------------------------------------------
# Response metadata file sau khi confirm thành công
# ---------------------------------------------------------------------------

class FileResponse(BaseModel):
    id: int
    filename: str
    s3_key: str
    file_size: int
    content_type: str
    repository_id: int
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
    repository_id: int
    uploaded_by: int | None
    uploader: UploaderInfo | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Response khi mở/download file
# ---------------------------------------------------------------------------

class FileDownloadResponse(BaseModel):
    """Presigned GET URL — client dùng để download thẳng từ S3."""
    filename: str
    content_type: str
    file_size: int
    download_url: str
    expires_in: int
