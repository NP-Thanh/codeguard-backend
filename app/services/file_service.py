import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core.s3 import (
    DOWNLOAD_URL_EXPIRES,
    UPLOAD_URL_EXPIRES,
    build_s3_version_key,
    check_s3_object_exists,
    delete_file_from_s3,
    generate_download_presigned_url,
    generate_upload_presigned_url,
    rename_s3_object,
)
from app.models.file import File
from app.models.file_version import FileVersion
from app.models.folder import Folder
from app.models.repository import Repository
from app.models.user import User
from app.schemas.file import (
    FileDownloadResponse,
    FileVersionDownloadResponse,
    UploadURLResponse,
)
from app.services.commit_service import create_commit


# ---------------------------------------------------------------------------
# Helpers kiểm tra quyền / tìm record
# ---------------------------------------------------------------------------

def get_repo_or_raise(db: Session, repo_id: int) -> Repository:
    repo = db.scalar(select(Repository).where(Repository.id == repo_id))
    if repo is None:
        raise LookupError("Repository not found")
    return repo


def assert_repo_owner(repo: Repository, user: User) -> None:
    if repo.owner_id != user.id:
        raise PermissionError("Only the repository owner can perform this action")


def assert_write_access(db: Session, repo: Repository, user: User) -> None:
    """Owner hoặc active member được upload/sửa."""
    from app.services.member_service import is_active_member
    if repo.owner_id != user.id and not is_active_member(db, repo.id, user.id):
        raise PermissionError("Only the repository owner or active members can perform this action")


def assert_read_access(db: Session, repo: Repository, user: User) -> None:
    """Với repo private: owner hoặc active member mới xem được. Repo public: ai cũng xem."""
    if repo.is_private and repo.owner_id != user.id:
        from app.services.member_service import is_active_member
        if not is_active_member(db, repo.id, user.id):
            raise PermissionError("You do not have access to this repository")


def get_folder_or_raise(db: Session, repo_id: int, folder_id: int) -> Folder:
    folder = db.scalar(
        select(Folder).where(
            Folder.id == folder_id,
            Folder.repository_id == repo_id,
        )
    )
    if folder is None:
        raise LookupError("Folder not found")
    return folder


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
# Bước 1: Xin presigned PUT URL — phân biệt create vs update
# ---------------------------------------------------------------------------

def request_upload_url(
    db: Session,
    repo: Repository,
    uploader: User,
    filename: str,
    content_type: str,
    folder_id: int | None,
) -> UploadURLResponse:
    """
    Kiểm tra file đã tồn tại hay chưa trong folder đó:
    - Chưa tồn tại → action='create', version 1
    - Đã tồn tại   → action='update', version = current + 1

    Chưa ghi DB — chỉ ghi sau khi client confirm.
    """
    # Lấy folder_path để build s3_key
    folder_path: str | None = None
    if folder_id is not None:
        folder = get_folder_or_raise(db, repo.id, folder_id)
        folder_path = folder.path

    existing = db.scalar(
        select(File).where(
            File.repository_id == repo.id,
            File.folder_id == folder_id,
            File.filename == filename,
        )
    )

    if existing is None:
        # --- Upload mới ---
        next_version = 1
        s3_key = build_s3_version_key(repo.id, filename, next_version, folder_path)
        action = "create"
        existing_file_id = None
    else:
        # --- Update ---
        next_version = existing.current_version + 1
        s3_key = build_s3_version_key(repo.id, filename, next_version, folder_path)
        action = "update"
        existing_file_id = existing.id

    upload_url = generate_upload_presigned_url(
        s3_key=s3_key,
        content_type=content_type,
        expires_in=UPLOAD_URL_EXPIRES,
    )

    return UploadURLResponse(
        upload_url=upload_url,
        s3_key=s3_key,
        expires_in=UPLOAD_URL_EXPIRES,
        action=action,
        existing_file_id=existing_file_id,
        next_version=next_version,
    )


# ---------------------------------------------------------------------------
# Bước 2: Confirm — tạo File + FileVersion (create) hoặc chỉ FileVersion (update)
# ---------------------------------------------------------------------------

def confirm_upload(
    db: Session,
    repo: Repository,
    uploader: User,
    s3_key: str,
    filename: str,
    content_type: str,
    folder_id: int | None,
    existing_file_id: int | None,
    commit_message: str | None,
) -> File:
    """
    Xác minh file đã có trên S3, sau đó:
    - existing_file_id = None → tạo File mới + FileVersion v1
    - existing_file_id != None → tạo FileVersion v(n+1), cập nhật File
    """
    # Không cho confirm s3_key đã tồn tại trong file_versions (với is_current=True)
    already = db.scalar(
        select(FileVersion).where(
            FileVersion.s3_key == s3_key,
            FileVersion.is_current == True,  # noqa: E712
        )
    )
    if already:
        raise ValueError("This s3_key has already been confirmed")

    # Validate s3_key phải thuộc repo này (chống client gửi s3_key của repo khác)
    expected_prefix = f"repos/{repo.id}/"
    if not s3_key.startswith(expected_prefix):
        raise ValueError("Invalid s3_key: does not belong to this repository")

    exists, file_size = check_s3_object_exists(s3_key)
    if not exists:
        raise LookupError(
            "File not found on S3. The upload URL may have expired or the upload did not complete."
        )

    if existing_file_id is None:
        # === CREATE ===
        # Kiểm tra trùng tên lần cuối (race condition guard)
        duplicate = db.scalar(
            select(File).where(
                File.repository_id == repo.id,
                File.folder_id == folder_id,
                File.filename == filename,
            )
        )
        if duplicate:
            raise ValueError(
                f"File '{filename}' already exists. Use existing_file_id to update it."
            )

        # Lấy folder_path để build s3_key cho file record
        folder_path: str | None = None
        if folder_id is not None:
            folder = get_folder_or_raise(db, repo.id, folder_id)
            folder_path = folder.path

        # Mỗi lần confirm là một commit trong lịch sử repo
        commit = create_commit(
            db,
            repo,
            uploader,
            commit_message or f"Add '{filename}'",
        )

        # files.s3_key trỏ thẳng về s3_key của version hiện tại
        # (không dùng canonical key ảo nữa — object thực tế trên S3 là version key)
        file_record = File(
            filename=filename,
            s3_key=s3_key,          # s3_key của v1 = repos/{repo_id}/{folder}/versions/1/{filename}
            file_size=file_size,
            content_type=content_type,
            current_version=1,
            repository_id=repo.id,
            folder_id=folder_id,
            uploaded_by=uploader.id,
        )
        db.add(file_record)
        db.flush()  # cần file_record.id trước khi tạo version

        version = FileVersion(
            file_id=file_record.id,
            version_number=1,
            s3_key=s3_key,
            file_size=file_size,
            content_type=content_type,
            commit_message=commit_message,
            uploaded_by=uploader.id,
            is_current=True,
            commit_id=commit.id,
        )
        db.add(version)

    else:
        # === UPDATE ===
        file_record = get_file_or_raise(db, repo.id, existing_file_id)
        if file_record.filename != filename or file_record.folder_id != folder_id:
            raise ValueError(
                "filename hoặc folder_id không khớp với file hiện tại"
            )

        next_version = file_record.current_version + 1

        # Mỗi lần update file cũng là một commit trong lịch sử repo
        commit = create_commit(
            db,
            repo,
            uploader,
            commit_message or f"Update '{filename}'",
        )

        # Đánh dấu tất cả version cũ là not current
        old_versions = db.scalars(
            select(FileVersion).where(
                FileVersion.file_id == file_record.id,
                FileVersion.is_current == True,  # noqa: E712
            )
        ).all()
        for v in old_versions:
            v.is_current = False

        version = FileVersion(
            file_id=file_record.id,
            version_number=next_version,
            s3_key=s3_key,
            file_size=file_size,
            content_type=content_type,
            commit_message=commit_message,
            uploaded_by=uploader.id,
            is_current=True,
            commit_id=commit.id,
        )
        db.add(version)

        # Cập nhật file_record trỏ về s3_key của version mới nhất
        file_record.s3_key = s3_key     # s3_key của version này chính là object thực tế trên S3
        file_record.file_size = file_size
        file_record.content_type = content_type
        file_record.current_version = next_version

    db.commit()
    db.refresh(file_record)
    return file_record


def _get_folder_path(db: Session, repo_id: int, folder_id: int | None) -> str | None:
    if folder_id is None:
        return None
    folder = db.scalar(
        select(Folder).where(Folder.id == folder_id, Folder.repository_id == repo_id)
    )
    return folder.path if folder else None


# ---------------------------------------------------------------------------
# List files trong repo (theo folder hoặc tất cả)
# ---------------------------------------------------------------------------

def list_files(
    db: Session,
    repo: Repository,
    folder_id: int | None = None,
    folder_filter_active: bool = False,
) -> list[File]:
    """
    folder_filter_active=True  → lọc theo folder_id (kể cả None = root)
    folder_filter_active=False → trả về tất cả file trong repo
    """
    stmt = select(File).where(File.repository_id == repo.id)
    if folder_filter_active:
        stmt = stmt.where(File.folder_id == folder_id)
    stmt = stmt.order_by(File.filename)
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# Download file (version hiện tại)
# ---------------------------------------------------------------------------

def open_file(db: Session, file_record: File) -> FileDownloadResponse:
    """
    Luôn lấy s3_key từ FileVersion is_current=True thay vì files.s3_key
    để tránh trường hợp files.s3_key lưu canonical key ảo (data cũ).
    """
    current_ver = db.scalar(
        select(FileVersion).where(
            FileVersion.file_id == file_record.id,
            FileVersion.is_current == True,  # noqa: E712
        )
    )
    if current_ver is None:
        raise LookupError("No current version found for this file")

    url = generate_download_presigned_url(
        s3_key=current_ver.s3_key,
        expires_in=DOWNLOAD_URL_EXPIRES,
    )
    return FileDownloadResponse(
        filename=file_record.filename,
        content_type=current_ver.content_type,
        file_size=current_ver.file_size,
        download_url=url,
        expires_in=DOWNLOAD_URL_EXPIRES,
        version_number=current_ver.version_number,
    )


# ---------------------------------------------------------------------------
# Xóa file (xóa S3 object tất cả versions + DB records)
# ---------------------------------------------------------------------------

def delete_file(db: Session, file_record: File) -> None:
    # Xóa từng version trên S3
    versions = db.scalars(
        select(FileVersion).where(FileVersion.file_id == file_record.id)
    ).all()
    for v in versions:
        try:
            delete_file_from_s3(v.s3_key)
        except RuntimeError as exc:
            logger.warning("S3 delete failed for key %s: %s", v.s3_key, exc)

    db.delete(file_record)  # cascade xóa hết FileVersion rows
    db.commit()


# ---------------------------------------------------------------------------
# Rename file
# ---------------------------------------------------------------------------

def rename_file(db: Session, repo: Repository, file_record: File, new_filename: str) -> File:
    # Kiểm tra trùng tên trong cùng folder
    duplicate = db.scalar(
        select(File).where(
            File.repository_id == repo.id,
            File.folder_id == file_record.folder_id,
            File.filename == new_filename,
            File.id != file_record.id,
        )
    )
    if duplicate:
        raise ValueError(f"File '{new_filename}' already exists in this location")

    folder_path = _get_folder_path(db, repo.id, file_record.folder_id)
    new_s3_key = build_s3_version_key(
        repo.id, new_filename, file_record.current_version, folder_path
    )

    # Cập nhật s3_key trên FileVersion is_current và rename S3 object
    current_ver = db.scalar(
        select(FileVersion).where(
            FileVersion.file_id == file_record.id,
            FileVersion.is_current == True,  # noqa: E712
        )
    )
    old_s3_key = current_ver.s3_key if current_ver else file_record.s3_key

    # Rename trên S3 trước — nếu fail thì không cập nhật DB
    rename_s3_object(old_s3_key, new_s3_key)

    file_record.filename = new_filename
    file_record.s3_key = new_s3_key
    if current_ver:
        current_ver.s3_key = new_s3_key

    db.commit()
    db.refresh(file_record)
    return file_record


# ---------------------------------------------------------------------------
# Lịch sử version
# ---------------------------------------------------------------------------

def list_versions(db: Session, file_record: File) -> list[FileVersion]:
    return list(
        db.scalars(
            select(FileVersion)
            .where(FileVersion.file_id == file_record.id)
            .order_by(FileVersion.version_number)
        ).all()
    )


def get_version_or_raise(db: Session, file_id: int, version_number: int) -> FileVersion:
    v = db.scalar(
        select(FileVersion).where(
            FileVersion.file_id == file_id,
            FileVersion.version_number == version_number,
        )
    )
    if v is None:
        raise LookupError(f"Version {version_number} not found")
    return v


def download_version(file_record: File, version: FileVersion) -> FileVersionDownloadResponse:
    url = generate_download_presigned_url(
        s3_key=version.s3_key,
        expires_in=DOWNLOAD_URL_EXPIRES,
    )
    return FileVersionDownloadResponse(
        filename=file_record.filename,
        version_number=version.version_number,
        content_type=version.content_type,
        file_size=version.file_size,
        download_url=url,
        expires_in=DOWNLOAD_URL_EXPIRES,
    )


# ---------------------------------------------------------------------------
# Restore về một version cũ
# ---------------------------------------------------------------------------

def restore_version(
    db: Session,
    repo: Repository,
    file_record: File,
    version: FileVersion,
    restorer: User,
    commit_message: str | None,
) -> File:
    """
    Khôi phục file về nội dung của version_number đã chỉ định bằng cách
    tạo một FileVersion mới (v = current + 1) có s3_key trỏ về cùng S3
    object với version cũ — không copy dữ liệu trên S3.

    Ví dụ: file đang ở v3, restore về v1 → tạo v4 với s3_key của v1.
    Lịch sử không bị xóa, v1/v2/v3 vẫn còn nguyên.

    Raise ValueError : không thể restore về chính version hiện tại.
    """
    if version.version_number == file_record.current_version:
        raise ValueError(
            f"Version {version.version_number} is already the current version"
        )

    next_version = file_record.current_version + 1
    restore_message = (
        commit_message
        or f"Restored to version {version.version_number}"
    )

    # Restore per-file cũng tạo một commit riêng trong timeline repo
    commit = create_commit(
        db,
        repo,
        restorer,
        restore_message,
    )

    # Bỏ flag is_current của version hiện tại
    old_current = db.scalars(
        select(FileVersion).where(
            FileVersion.file_id == file_record.id,
            FileVersion.is_current == True,  # noqa: E712
        )
    ).all()
    for v in old_current:
        v.is_current = False

    # Tạo version mới trỏ về cùng s3_key với version được restore
    new_version = FileVersion(
        file_id=file_record.id,
        version_number=next_version,
        s3_key=version.s3_key,
        file_size=version.file_size,
        content_type=version.content_type,
        commit_message=restore_message,
        restored_from_version=version.version_number,
        uploaded_by=restorer.id,
        is_current=True,
        commit_id=commit.id,
    )
    db.add(new_version)

    # Cập nhật file_record
    file_record.file_size = version.file_size
    file_record.content_type = version.content_type
    file_record.current_version = next_version
    # s3_key canonical của file trỏ về nội dung mới nhất (giữ nguyên path, chỉ nội dung thay đổi)

    db.commit()
    db.refresh(file_record)
    return file_record
