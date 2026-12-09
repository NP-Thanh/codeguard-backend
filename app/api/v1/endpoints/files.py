from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.user import User
from app.schemas.file import (
    FileDownloadResponse,
    FileListResponse,
    FileResponse,
    UploadConfirmRequest,
    UploadURLRequest,
    UploadURLResponse,
)
from app.schemas.user import MessageResponse
from app.services.file_service import (
    assert_repo_owner,
    confirm_upload,
    delete_file,
    get_file_or_raise,
    get_repo_or_raise,
    list_files,
    open_file,
    request_upload_url,
)
from app.services.member_service import is_active_member

router = APIRouter(
    prefix="/repositories/{repo_id}/files",
    tags=["Files"]
)


def _get_repo_and_assert_owner(repo_id: int, user: User, db: Session):
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    try:
        assert_repo_owner(repo, user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    return repo


def _get_repo_and_assert_upload_access(repo_id: int, user: User, db: Session):
    """Owner hoặc thành viên active đều được upload."""
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if repo.owner_id != user.id and not is_active_member(db, repo_id, user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the repository owner or active members can upload files"
        )

    return repo


def _get_repo_and_assert_access(repo_id: int, user: User, db: Session):
    """Cho phép owner xem, hoặc bất kỳ user đăng nhập nếu repo public."""
    try:
        repo = get_repo_or_raise(db, repo_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if repo.is_private and repo.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this repository"
        )

    return repo


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/files/upload-url
# Bước 1: Xin presigned PUT URL để upload thẳng lên S3
# ---------------------------------------------------------------------------
@router.post(
    "/upload-url",
    response_model=UploadURLResponse,
    status_code=status.HTTP_200_OK,
    summary="Xin presigned URL để upload file lên S3"
)
def get_upload_url(
    repo_id: int,
    body: UploadURLRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_and_assert_upload_access(repo_id, current_user, db)

    try:
        return request_upload_url(
            db=db,
            repo=repo,
            uploader=current_user,
            filename=body.filename,
            content_type=body.content_type,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/files/confirm
# Bước 2: Client báo đã upload xong → backend verify S3 rồi ghi DB
# ---------------------------------------------------------------------------
@router.post(
    "/confirm",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Xác nhận upload hoàn tất và lưu metadata"
)
def confirm_file_upload(
    repo_id: int,
    body: UploadConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_and_assert_upload_access(repo_id, current_user, db)

    try:
        return confirm_upload(
            db=db,
            repo=repo,
            uploader=current_user,
            s3_key=body.s3_key,
            filename=body.filename,
            content_type=body.content_type,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files
# Danh sách file trong repo
# ---------------------------------------------------------------------------
@router.get(
    "",
    response_model=list[FileListResponse],
    summary="Danh sách file trong repo"
)
def list_repo_files(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_and_assert_access(repo_id, current_user, db)
    return list_files(db, repo)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/files/{file_id}/download
# Lấy presigned GET URL để mở/download file
# ---------------------------------------------------------------------------
@router.get(
    "/{file_id}/download",
    response_model=FileDownloadResponse,
    summary="Lấy presigned URL để download/mở file"
)
def download_file(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_and_assert_access(repo_id, current_user, db)

    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    try:
        return open_file(file_record)
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id}/files/{file_id}
# Xóa file — chỉ owner repo
# ---------------------------------------------------------------------------
@router.delete(
    "/{file_id}",
    response_model=MessageResponse,
    summary="Xóa file (chỉ owner repo)"
)
def delete_repo_file(
    repo_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    _get_repo_and_assert_owner(repo_id, current_user, db)

    try:
        file_record = get_file_or_raise(db, repo_id, file_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    try:
        delete_file(db, file_record)
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))

    return {"message": f"File '{file_record.filename}' deleted successfully"}
