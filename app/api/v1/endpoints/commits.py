from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.user import User
from app.schemas.commit import (
    CommitDetailResponse,
    CommitFileVersion,
    CommitInfo,
    RestoreCommitRequest,
    RestoreCommitResult,
)
from app.services.commit_service import (
    get_commit_or_raise,
    get_commit_versions,
    list_commits,
    restore_commit,
)
from app.services.file_service import (
    assert_read_access,
    assert_repo_owner,
    assert_write_access,
    get_repo_or_raise,
)

router = APIRouter(
    prefix="/repositories/{repo_id}/commits",
    tags=["Commits"],
)


# ---------------------------------------------------------------------------
# Dependency helpers — tái dùng pattern của files.py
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


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/commits — danh sách commit của repo
# ---------------------------------------------------------------------------
@router.get(
    "",
    response_model=list[CommitInfo],
    summary="Danh sách commit của repository (mới nhất trước)",
)
def list_repo_commits(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_read(repo_id, current_user, db)
    return list_commits(db, repo)


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/commits/{commit_id} — chi tiết một commit
# ---------------------------------------------------------------------------
@router.get(
    "/{commit_id}",
    response_model=CommitDetailResponse,
    summary="Chi tiết commit: các file và version thuộc commit",
)
def get_commit_detail(
    repo_id: int,
    commit_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_read(repo_id, current_user, db)
    try:
        commit = get_commit_or_raise(db, repo.id, commit_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    versions = get_commit_versions(db, commit)

    version_rows = [
        CommitFileVersion(
            file_id=v.file_id,
            filename=v.file.filename if v.file else f"file #{v.file_id}",
            folder_id=v.file.folder_id if v.file else None,
            version_number=v.version_number,
            file_size=v.file_size,
            content_type=v.content_type,
            is_current=v.is_current,
            restored_from_version=v.restored_from_version,
        )
        for v in versions
    ]

    return CommitDetailResponse(
        id=commit.id,
        repository_id=commit.repository_id,
        message=commit.message,
        author=commit.author,
        files_changed=len({v.file_id for v in versions}),
        created_at=commit.created_at,
        versions=version_rows,
    )


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/commits/{commit_id}/restore
# Khôi phục toàn repo về trạng thái của commit này
# ---------------------------------------------------------------------------
@router.post(
    "/{commit_id}/restore",
    response_model=RestoreCommitResult,
    summary="Khôi phục cả repository về trạng thái tại commit này",
)
def restore_repo_commit(
    repo_id: int,
    commit_id: int,
    body: RestoreCommitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _repo_write(repo_id, current_user, db)
    try:
        commit = get_commit_or_raise(db, repo.id, commit_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    new_commit, restored, skipped = restore_commit(
        db=db,
        repo=repo,
        commit=commit,
        restorer=current_user,
        commit_message=body.commit_message,
    )

    return RestoreCommitResult(
        commit=CommitInfo.model_validate(new_commit),
        restored_files=restored,
        skipped_files=skipped,
    )
