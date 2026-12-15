from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.user import User
from app.schemas.folder import FolderCreate, FolderRename, FolderResponse, FolderTreeNode, RepoTreeResponse
from app.schemas.user import MessageResponse
from app.services.folder_service import (
    create_folder,
    delete_folder,
    get_folder_or_raise,
    get_folder_tree,
    list_folders,
    rename_folder,
)
from app.services.file_service import (
    get_repo_or_raise,
    assert_repo_owner,
    assert_write_access,
    assert_read_access,
)

router = APIRouter(
    prefix="/repositories/{repo_id}/folders",
    tags=["Folders"],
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
        assert_read_access(repo, user)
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
# POST /repositories/{repo_id}/folders
# Tạo folder mới
# ---------------------------------------------------------------------------
@router.post(
    "",
    response_model=FolderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo folder mới trong repo",
)
def create_repo_folder(
    repo_id: int,
    body: FolderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        return create_folder(
            db=db,
            repo=repo,
            creator=current_user,
            name=body.name,
            parent_id=body.parent_id,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/folders
# Danh sách folder phẳng
# ---------------------------------------------------------------------------
@router.get(
    "",
    response_model=list[FolderResponse],
    summary="Danh sách folder trong repo (phẳng)",
)
def list_repo_folders(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_read(repo_id, current_user, db)
    return list_folders(db, repo)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/folders/tree
# Cấu trúc cây thư mục
# ---------------------------------------------------------------------------
@router.get(
    "/tree",
    response_model=RepoTreeResponse,
    summary="Cấu trúc cây thư mục (kèm file trong từng folder và root)",
)
def get_repo_folder_tree(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_read(repo_id, current_user, db)
    return get_folder_tree(db, repo)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/folders/{folder_id}
# Chi tiết một folder
# ---------------------------------------------------------------------------
@router.get(
    "/{folder_id}",
    response_model=FolderResponse,
    summary="Chi tiết một folder",
)
def get_repo_folder(
    repo_id: int,
    folder_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_read(repo_id, current_user, db)
    try:
        return get_folder_or_raise(db, repo_id, folder_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ---------------------------------------------------------------------------
# PATCH /repositories/{repo_id}/folders/{folder_id}
# Đổi tên folder
# ---------------------------------------------------------------------------
@router.patch(
    "/{folder_id}",
    response_model=FolderResponse,
    summary="Đổi tên folder",
)
def rename_repo_folder(
    repo_id: int,
    folder_id: int,
    body: FolderRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        folder = get_folder_or_raise(db, repo_id, folder_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        return rename_folder(db, repo, folder, body.name)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id}/folders/{folder_id}
# Xóa folder — chỉ owner
# ---------------------------------------------------------------------------
@router.delete(
    "/{folder_id}",
    response_model=MessageResponse,
    summary="Xóa folder (chỉ owner repo)",
)
def delete_repo_folder(
    repo_id: int,
    folder_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _repo_owner(repo_id, current_user, db)
    try:
        folder = get_folder_or_raise(db, repo_id, folder_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    folder_path = folder.path
    delete_folder(db, folder)
    return {"message": f"Folder '{folder_path}' and all its contents deleted successfully"}
