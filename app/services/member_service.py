from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.repo_member import RepoMember
from app.models.repository import Repository
from app.models.user import User


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_member_record(
    db: Session,
    repo_id: int,
    user_id: int
) -> RepoMember | None:
    return db.scalar(
        select(RepoMember).where(
            RepoMember.repository_id == repo_id,
            RepoMember.user_id == user_id,
        )
    )


def is_active_member(db: Session, repo_id: int, user_id: int) -> bool:
    """Kiểm tra user có phải thành viên active của repo không."""
    record = _get_member_record(db, repo_id, user_id)
    return record is not None and record.status == "active"


# ---------------------------------------------------------------------------
# Owner mời thành viên
# ---------------------------------------------------------------------------

def invite_member(
    db: Session,
    repo: Repository,
    owner: User,
    invitee_username: str,
) -> RepoMember:
    """
    Owner gửi lời mời cho user có username = invitee_username.

    Raise PermissionError  : người gọi không phải owner.
    Raise LookupError      : không tìm thấy user được mời.
    Raise ValueError       : user được mời đã là owner, đã được mời pending,
                             hoặc đã là thành viên active.
    """
    if repo.owner_id != owner.id:
        raise PermissionError("Only the repository owner can invite members")

    invitee = db.scalar(select(User).where(User.username == invitee_username))
    if invitee is None:
        raise LookupError(f"User '{invitee_username}' not found")

    if invitee.id == repo.owner_id:
        raise ValueError("Cannot invite the repository owner as a member")

    existing = _get_member_record(db, repo.id, invitee.id)
    if existing:
        if existing.status == "pending":
            raise ValueError(f"User '{invitee_username}' has already been invited and is pending acceptance")
        raise ValueError(f"User '{invitee_username}' is already a member of this repository")

    record = RepoMember(
        repository_id=repo.id,
        user_id=invitee.id,
        status="pending",
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return record


# ---------------------------------------------------------------------------
# User được mời chấp nhận lời mời
# ---------------------------------------------------------------------------

def accept_invitation(
    db: Session,
    repo: Repository,
    current_user: User,
) -> RepoMember:
    """
    User chấp nhận lời mời vào repo.

    Raise LookupError : không có lời mời pending nào cho user này.
    """
    record = _get_member_record(db, repo.id, current_user.id)

    if record is None or record.status != "pending":
        raise LookupError("No pending invitation found for this repository")

    record.status = "active"
    record.joined_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(record)

    return record


# ---------------------------------------------------------------------------
# Member tự rời repo
# ---------------------------------------------------------------------------

def leave_repo(
    db: Session,
    repo: Repository,
    current_user: User,
) -> None:
    """
    Member (active hoặc pending) tự rời khỏi repo.

    Raise PermissionError : owner không thể rời repo của chính mình.
    Raise LookupError     : user không thuộc repo này.
    """
    if repo.owner_id == current_user.id:
        raise PermissionError("Repository owner cannot leave their own repository")

    record = _get_member_record(db, repo.id, current_user.id)
    if record is None:
        raise LookupError("You are not a member of this repository")

    db.delete(record)
    db.commit()


# ---------------------------------------------------------------------------
# Owner xóa thành viên (hoặc thu hồi lời mời)
# ---------------------------------------------------------------------------

def remove_member(
    db: Session,
    repo: Repository,
    owner: User,
    target_user_id: int,
) -> None:
    """
    Owner xóa thành viên khỏi repo (kể cả pending).

    Raise PermissionError : người gọi không phải owner.
    Raise ValueError      : không thể tự xóa chính mình (owner).
    Raise LookupError     : user không thuộc repo này.
    """
    if repo.owner_id != owner.id:
        raise PermissionError("Only the repository owner can remove members")

    if target_user_id == owner.id:
        raise ValueError("Owner cannot remove themselves from the repository")

    record = _get_member_record(db, repo.id, target_user_id)
    if record is None:
        raise LookupError("User is not a member of this repository")

    db.delete(record)
    db.commit()


# ---------------------------------------------------------------------------
# Danh sách thành viên
# ---------------------------------------------------------------------------

def list_members(
    db: Session,
    repo: Repository,
) -> list[RepoMember]:
    """Trả về tất cả thành viên (pending + active) của repo."""
    return list(
        db.scalars(
            select(RepoMember)
            .where(RepoMember.repository_id == repo.id)
            .order_by(RepoMember.invited_at)
        ).all()
    )
