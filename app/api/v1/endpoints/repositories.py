from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.repository import Repository
from app.models.user import User
from app.schemas.repository import (
    RepositoryCreate,
    RepositoryListResponse,
    RepositoryResponse,
    RepositoryUpdate,
)
from app.schemas.user import MessageResponse
from app.services.repository_service import (
    create_repository,
    delete_repository,
    get_repository_by_id,
    list_repositories,
    update_repository,
)

router = APIRouter(prefix="/repositories", tags=["Repositories"])

_optional_bearer = HTTPBearer(auto_error=False)


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
    db: Session = Depends(get_db)
) -> User | None:
    """
    Dependency trả về User nếu token hợp lệ, None nếu không có token.
    Không raise lỗi — dùng cho các endpoint cho phép cả anonymous lẫn authenticated.
    """
    if credentials is None:
        return None

    from app.core.redis import is_token_blacklisted
    from app.core.security import decode_token

    try:
        payload = decode_token(credentials.credentials)
        user_id = int(payload["sub"])
        jti = payload["jti"]
    except Exception:
        return None

    if is_token_blacklisted(jti):
        return None

    user = db.scalar(select(User).where(User.id == user_id))

    if not user or not user.is_active:
        return None

    return user


def _get_repo_or_404(repo_id: int, db: Session) -> Repository:
    repo = db.scalar(select(Repository).where(Repository.id == repo_id))
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found"
        )
    return repo


# ---------------------------------------------------------------------------
# POST /repositories — Tạo repo (bắt buộc đăng nhập)
# ---------------------------------------------------------------------------
@router.post(
    "",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED
)
def create_repo(
    data: RepositoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        return create_repository(db, data, current_user)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )


# ---------------------------------------------------------------------------
# GET /repositories — Danh sách repo
# ---------------------------------------------------------------------------
@router.get("", response_model=list[RepositoryListResponse])
def list_repos(
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    return list_repositories(db, current_user)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id} — Chi tiết một repo
# ---------------------------------------------------------------------------
@router.get("/{repo_id}", response_model=RepositoryResponse)
def get_repo(
    repo_id: int,
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    repo = get_repository_by_id(db, repo_id, current_user)

    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found"
        )

    return repo


# ---------------------------------------------------------------------------
# PATCH /repositories/{repo_id} — Cập nhật repo (chỉ chủ sở hữu)
# ---------------------------------------------------------------------------
@router.patch("/{repo_id}", response_model=RepositoryResponse)
def update_repo(
    repo_id: int,
    data: RepositoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_or_404(repo_id, db)

    if repo.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update this repository"
        )

    return update_repository(db, repo, data)


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id} — Xóa repo (chỉ chủ sở hữu)
# ---------------------------------------------------------------------------
@router.delete("/{repo_id}", response_model=MessageResponse)
def delete_repo(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    repo = _get_repo_or_404(repo_id, db)

    if repo.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can delete this repository"
        )

    delete_repository(db, repo)

    return {"message": "Repository deleted successfully"}
