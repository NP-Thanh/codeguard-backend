from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.user import User
from app.schemas.file import (
    FileDownloadResponse,
    FileListResponse,
    FileRename,
    FileResponse,
    FileVersionDownloadResponse,
    FileVersionResponse,
    RestoreVersionRequest,
    UploadConfirmRequest,
    UploadURLRequest,
    UploadURLResponse,
)
from app.schemas.user import MessageResponse
from app.services.file_service import (
    assert_read_access,
    assert_repo_owner,
    assert_write_access,
    confirm_upload,
    delete_file,
    download_version,
    get_file_or_raise,
    get_repo_or_raise,
    get_version_or_raise,
    list_files,
    list_versions,
    open_file,
    rename_file,
    request_upload_url,
    restore_version,
)

router = APIRouter(
    prefix="/repositories/{repo_id}/files",
    tags=["Files"],
)


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------

def _repo_read(repo_id: int, user: User, db: Session):
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        assert_read_access(db, repo, user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    return repo


def _repo_write(repo_id: int, user: User, db: Session):
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        assert_write_access(db, repo, user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    return repo


def _repo_owner(repo_id: int, user: User, db: Session):
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        assert_repo_owner(repo, user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    return repo


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/files/upload-url
# Bước 1: Xin presigned PUT URL
# Response tự động phân biệt action='create' hoặc 'update'
# ---------------------------------------------------------------------------
@router.post(
    "/upload-url",
    response_model=UploadURLResponse,
    status_code=status.HTTP_200_OK,
    summary="Xin presigned URL để upload file lên S3 (tự phát hiện create vs update)",
)
def get_upload_url(
    repo_id: int,
    body: UploadURLRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        return request_upload_url(
            db=db,
            repo=repo,
            uploader=current_user,
            filename=body.filename,
            content_type=body.content_type,
            folder_id=body.folder_id,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/files/confirm
# Bước 2: Client báo đã PUT xong → backend verify S3 rồi ghi DB
# ---------------------------------------------------------------------------
@router.post(
    "/confirm",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Xác nhận upload hoàn tất và lưu metadata",
)
def confirm_file_upload(
    repo_id: int,
    body: UploadConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        return confirm_upload(
            db=db,
            repo=repo,
            uploader=current_user,
            s3_key=body.s3_key,
            filename=body.filename,
            content_type=body.content_type,
            folder_id=body.folder_id,
            existing_file_id=body.existing_file_id,
            commit_message=body.commit_message,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files
# Danh sách file (toàn repo hoặc lọc theo folder)
# ---------------------------------------------------------------------------
@router.get(
    "",
    response_model=list[FileListResponse],
    summary="Danh sách file trong repo",
)
def list_repo_files(
    repo_id: int,
    folder_id: int | None = Query(default=None, description="Lọc theo folder. Bỏ trống = tất cả."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_read(repo_id, current_user, db)
    folder_filter_active = folder_id is not None
    return list_files(db, repo, folder_id=folder_id, folder_filter_active=folder_filter_active)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files/{file_id}
# Metadata chi tiết một file
# ---------------------------------------------------------------------------
@router.get(
    "/{file_id}",
    response_model=FileResponse,
    summary="Metadata chi tiết một file",
)
def get_file_detail(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_read(repo_id, current_user, db)
    try:
        return get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files/{file_id}/download
# Lấy presigned GET URL cho version hiện tại
# ---------------------------------------------------------------------------
@router.get(
    "/{file_id}/download",
    response_model=FileDownloadResponse,
    summary="Lấy presigned URL để download/mở file (version hiện tại)",
)
def download_file(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_read(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        return open_file(db, file_record)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# PATCH /repositories/{repo_id}/files/{file_id}
# Đổi tên file — owner hoặc active member
# ---------------------------------------------------------------------------
@router.patch(
    "/{file_id}",
    response_model=FileResponse,
    summary="Đổi tên file",
)
def rename_repo_file(
    repo_id: int,
    file_id: int,
    body: FileRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        return rename_file(db, repo, file_record, body.filename)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id}/files/{file_id}
# Xóa file + tất cả versions trên S3 — chỉ owner repo
# ---------------------------------------------------------------------------
@router.delete(
    "/{file_id}",
    response_model=MessageResponse,
    summary="Xóa file và toàn bộ versions (chỉ owner repo)",
)
def delete_repo_file(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_owner(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        delete_file(db, file_record)
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))

    return {"message": f"File '{file_record.filename}' and all its versions deleted successfully"}


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files/{file_id}/versions
# Lịch sử version
# ---------------------------------------------------------------------------
@router.get(
    "/{file_id}/versions",
    response_model=list[FileVersionResponse],
    summary="Lịch sử version của file",
)
def list_file_versions(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_read(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    return list_versions(db, file_record)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files/{file_id}/versions/{version_number}/download
# Download một version cụ thể
# ---------------------------------------------------------------------------
@router.get(
    "/{file_id}/versions/{version_number}/download",
    response_model=FileVersionDownloadResponse,
    summary="Download một version cụ thể của file",
)
def download_file_version(
    repo_id: int,
    file_id: int,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_read(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        version = get_version_or_raise(db, file_id, version_number)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        return download_version(file_record, version)
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/files/{file_id}/versions/{version_number}/restore
# Khôi phục file về một version cũ — tạo version mới trỏ về S3 object cũ
# ---------------------------------------------------------------------------
@router.post(
    "/{file_id}/versions/{version_number}/restore",
    response_model=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Khôi phục file về một version cụ thể",
)
def restore_file_version(
    repo_id: int,
    file_id: int,
    version_number: int,
    body: RestoreVersionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Tạo một version mới (v = current + 1) có nội dung giống version_number đã chỉ định.
    Lịch sử cũ không bị xóa — có thể xem lại hoặc restore tiếp bất kỳ lúc nào.
    Quyền: owner hoặc active member.
    """
    repo = _repo_write(repo_id, current_user, db)
    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        version = get_version_or_raise(db, file_id, version_number)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        return restore_version(
            db=db,
            repo=repo,
            file_record=file_record,
            version=version,
            restorer=current_user,
            commit_message=body.commit_message,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
