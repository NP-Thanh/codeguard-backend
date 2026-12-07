from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.s3 import (
    DOWNLOAD_URL_EXPIRES,
    UPLOAD_URL_EXPIRES,
    build_s3_key,
    check_s3_object_exists,
    delete_file_from_s3,
    generate_download_presigned_url,
    generate_upload_presigned_url,
)
from app.models.file import File
from app.models.repository import Repository
from app.models.user import User
from app.schemas.file import FileDownloadResponse, UploadURLResponse


# ---------------------------------------------------------------------------
# Helpers kiểm tra quyền
# ---------------------------------------------------------------------------

def get_repo_or_raise(db: Session, repo_id: int) -> Repository:
    repo = db.scalar(select(Repository).where(Repository.id == repo_id))
    if repo is None:
        raise LookupError("Repository not found")
    return repo


def assert_repo_owner(repo: Repository, user: User) -> None:
    if repo.owner_id != user.id:
        raise PermissionError("Only the repository owner can perform this action")


# ---------------------------------------------------------------------------
# Bước 1: Tạo presigned PUT URL
# ---------------------------------------------------------------------------

def request_upload_url(
    db: Session,
    repo: Repository,
    uploader: User,
    filename: str,
    content_type: str,
) -> UploadURLResponse:
    """
    Kiểm tra trùng tên, tạo presigned PUT URL.
    Chưa ghi DB — chỉ ghi sau khi client confirm upload xong.
    """
    existing = db.scalar(
        select(File).where(
            File.repository_id == repo.id,
            File.filename == filename,
        )
    )
    if existing:
        raise ValueError(f"File '{filename}' already exists in this repository")

    s3_key = build_s3_key(repo.id, filename)

    upload_url = generate_upload_presigned_url(
        s3_key=s3_key,
        content_type=content_type,
        expires_in=UPLOAD_URL_EXPIRES,
    )

    return UploadURLResponse(
        upload_url=upload_url,
        s3_key=s3_key,
        expires_in=UPLOAD_URL_EXPIRES,
    )


# ---------------------------------------------------------------------------
# Bước 2: Confirm — client báo đã PUT xong, backend kiểm tra S3 rồi ghi DB
# ---------------------------------------------------------------------------

def confirm_upload(
    db: Session,
    repo: Repository,
    uploader: User,
    s3_key: str,
    filename: str,
    content_type: str,
) -> File:
    """
    Xác minh file đã thực sự tồn tại trên S3, sau đó tạo bản ghi DB.
    Raise LookupError nếu S3 chưa có file (client chưa upload hoặc URL hết hạn).
    Raise ValueError nếu file trùng tên đã được confirm trước đó.
    """
    # Không cho confirm trùng s3_key
    already_confirmed = db.scalar(
        select(File).where(File.s3_key == s3_key)
    )
    if already_confirmed:
        raise ValueError("This file has already been confirmed")

    # Kiểm tra S3
    exists, file_size = check_s3_object_exists(s3_key)
    if not exists:
        raise LookupError(
            "File not found on S3. The upload URL may have expired or the upload did not complete."
        )

    file_record = File(
        filename=filename,
        s3_key=s3_key,
        file_size=file_size,
        content_type=content_type,
        repository_id=repo.id,
        uploaded_by=uploader.id,
    )

    db.add(file_record)
    db.commit()
    db.refresh(file_record)

    return file_record


# ---------------------------------------------------------------------------
# List files trong repo
# ---------------------------------------------------------------------------

def list_files(db: Session, repo: Repository) -> list[File]:
    return list(
        db.scalars(
            select(File)
            .where(File.repository_id == repo.id)
            .order_by(File.filename)
        ).all()
    )


# ---------------------------------------------------------------------------
# Lấy metadata một file
# ---------------------------------------------------------------------------

def get_file_or_raise(db: Session, repo_id: int, file_id: int) -> File:
    file_record = db.scalar(
        select(File).where(
            File.id == file_id,
            File.repository_id == repo_id,
        )
    )
    if file_record is None:
        raise LookupError("File not found")
    return file_record


# ---------------------------------------------------------------------------
# Tạo presigned GET URL để mở/download file
# ---------------------------------------------------------------------------

def open_file(file_record: File) -> FileDownloadResponse:
    url = generate_download_presigned_url(
        s3_key=file_record.s3_key,
        expires_in=DOWNLOAD_URL_EXPIRES,
    )
    return FileDownloadResponse(
        filename=file_record.filename,
        content_type=file_record.content_type,
        file_size=file_record.file_size,
        download_url=url,
        expires_in=DOWNLOAD_URL_EXPIRES,
    )


# ---------------------------------------------------------------------------
# Xóa file
# ---------------------------------------------------------------------------

def delete_file(db: Session, file_record: File) -> None:
    # Xóa S3 trước, sau mới xóa DB
    delete_file_from_s3(file_record.s3_key)
    db.delete(file_record)
    db.commit()
