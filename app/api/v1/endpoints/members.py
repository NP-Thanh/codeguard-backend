from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.deps import get_db
from app.models.repository import Repository
from app.models.user import User
from app.schemas.repo_member import InviteMemberRequest, RepoMemberResponse
from app.schemas.user import MessageResponse
from app.services.member_service import (
    accept_invitation,
    invite_member,
    leave_repo,
    list_members,
    remove_member,
)

router = APIRouter(
    prefix="/repositories/{repo_id}/members",
    tags=["Members"]
)


def _get_repo_or_404(repo_id: int, db: Session) -> Repository:
    repo = db.scalar(select(Repository).where(Repository.id == repo_id))
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found"
        )
    return repo


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/members/invite
# Owner mời user khác tham gia repo
# ---------------------------------------------------------------------------
@router.post(
    "/invite",
    response_model=RepoMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Owner mời user khác tham gia repo"
)
def invite_member_to_repo(
    repo_id: int,
    body: InviteMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _get_repo_or_404(repo_id, db)

    try:
        return invite_member(db, repo, current_user, body.username)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


# ---------------------------------------------------------------------------
# POST /repositories/{repo_id}/members/accept
# User chấp nhận lời mời vào repo
# ---------------------------------------------------------------------------
@router.post(
    "/accept",
    response_model=RepoMemberResponse,
    summary="Chấp nhận lời mời tham gia repo"
)
def accept_repo_invitation(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _get_repo_or_404(repo_id, db)

    try:
        return accept_invitation(db, repo, current_user)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id}/members/me
# Member tự rời khỏi repo
# ---------------------------------------------------------------------------
@router.delete(
    "/me",
    response_model=MessageResponse,
    summary="Tự rời khỏi repo (member)"
)
def leave_repo_endpoint(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _get_repo_or_404(repo_id, db)

    try:
        leave_repo(db, repo, current_user)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    return {"message": "You have left the repository"}


# ---------------------------------------------------------------------------
# DELETE /repositories/{repo_id}/members/{user_id}
# Owner xóa thành viên (hoặc thu hồi lời mời pending)
# ---------------------------------------------------------------------------
@router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    summary="Owner xóa thành viên hoặc thu hồi lời mời"
)
def remove_repo_member(
    repo_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _get_repo_or_404(repo_id, db)

    try:
        remove_member(db, repo, current_user, user_id)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    return {"message": "Member removed successfully"}


# ---------------------------------------------------------------------------
# GET /repositories/{repo_id}/members
# Lấy danh sách thành viên (chỉ owner mới thấy pending, member thấy active)
# ---------------------------------------------------------------------------
@router.get(
    "",
    response_model=list[RepoMemberResponse],
    summary="Danh sách thành viên của repo"
)
def list_repo_members(
    repo_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = _get_repo_or_404(repo_id, db)

    # Phải là owner hoặc member active mới được xem danh sách
    from app.services.member_service import is_active_member
    if repo.owner_id != current_user.id and not is_active_member(db, repo.id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this repository's member list"
        )

    all_members = list_members(db, repo)

    # Non-owner chỉ thấy active members
    if repo.owner_id != current_user.id:
        all_members = [m for m in all_members if m.status == "active"]

    return all_members
