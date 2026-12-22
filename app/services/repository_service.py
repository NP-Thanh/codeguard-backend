from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.repo_member import RepoMember
from app.models.repository import Repository
from app.models.user import User
from app.schemas.repository import RepositoryCreate, RepositoryUpdate


def create_repository(
    db: Session,
    data: RepositoryCreate,
    owner: User
) -> Repository:
    # Tên repo phải unique trong phạm vi owner
    existing = db.scalar(
        select(Repository).where(
            Repository.name == data.name,
            Repository.owner_id == owner.id,
        )
    )
    if existing:
        raise ValueError(f"You already have a repository named '{data.name}'")

    repo = Repository(
        name=data.name,
        description=data.description,
        is_private=data.is_private,
        owner_id=owner.id
    )

    db.add(repo)
    db.commit()
    db.refresh(repo)

    return repo


def get_repository_by_id(
    db: Session,
    repo_id: int,
    current_user: User | None = None
) -> Repository | None:
    repo = db.scalar(
        select(Repository).where(Repository.id == repo_id)
    )

    if repo is None:
        return None

    # Repo private: owner hoặc active member mới được xem
    if repo.is_private:
        if current_user is None:
            return None
        if repo.owner_id != current_user.id:
            from app.services.member_service import is_active_member
            if not is_active_member(db, repo.id, current_user.id):
                return None

    return repo


def list_repositories(
    db: Session,
    current_user: User | None = None
) -> list[Repository]:
    """
    - Chưa đăng nhập: chỉ repo public.
    - Đã đăng nhập: repo public + repo private của chính mình + repo private được mời (active).
    """
    if current_user is None:
        stmt = select(Repository).where(Repository.is_private == False)  # noqa: E712
    else:
        active_member_repo_ids = select(RepoMember.repository_id).where(
            RepoMember.user_id == current_user.id,
            RepoMember.status == "active",
        )
        stmt = select(Repository).where(
            or_(
                Repository.is_private == False,  # noqa: E712
                Repository.owner_id == current_user.id,
                Repository.id.in_(active_member_repo_ids),
            )
        )

    return list(db.scalars(stmt).all())


def update_repository(
    db: Session,
    repo: Repository,
    data: RepositoryUpdate
) -> Repository:
    if data.description is not None:
        repo.description = data.description
    if data.is_private is not None:
        repo.is_private = data.is_private

    db.commit()
    db.refresh(repo)

    return repo


def delete_repository(db: Session, repo: Repository) -> None:
    db.delete(repo)
    db.commit()
