from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.file import File
from app.models.file_version import FileVersion
from app.models.repository import Repository
from app.models.user import User


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def create_commit(
    db: Session,
    repo: Repository,
    author: User,
    message: str | None,
) -> Commit:
    """
    Tạo Commit mới (chưa commit transaction — caller sẽ flush/commit).
    Luôn tạo commit kể cả khi message rỗng để timeline đầy đủ.
    """
    commit = Commit(
        repository_id=repo.id,
        author_id=author.id,
        message=message,
    )
    db.add(commit)
    db.flush()  # cần commit.id trước khi gán cho FileVersion
    return commit


def list_commits(db: Session, repo: Repository) -> list[Commit]:
    return list(
        db.scalars(
            select(Commit)
            .where(Commit.repository_id == repo.id)
            .order_by(Commit.created_at.desc(), Commit.id.desc())
        ).all()
    )


def get_commit_or_raise(db: Session, repo_id: int, commit_id: int) -> Commit:
    commit = db.scalar(
        select(Commit).where(
            Commit.id == commit_id,
            Commit.repository_id == repo_id,
        )
    )
    if commit is None:
        raise LookupError("Commit not found")
    return commit


def get_commit_versions(db: Session, commit: Commit) -> list[FileVersion]:
    """Các FileVersion thuộc commit, mới nhất trước (theo version_number desc)."""
    return list(
        db.scalars(
            select(FileVersion)
            .where(FileVersion.commit_id == commit.id)
            .order_by(FileVersion.version_number.desc())
        ).all()
    )


# ---------------------------------------------------------------------------
# Restore cả repo về trạng thái của một commit
# ---------------------------------------------------------------------------

def restore_commit(
    db: Session,
    repo: Repository,
    commit: Commit,
    restorer: User,
    commit_message: str | None,
) -> tuple[Commit, int, int]:
    """
    Khôi phục tất cả file về trạng thái tại `commit`.

    Với mỗi file có trong snapshot của commit:
      - File còn sống → tạo FileVersion mới (v = current + 1) trỏ về s3_key
        của version trong snapshot, gán vào commit restore mới.
      - File đã bị xóa vĩnh viễn → bỏ qua, đếm vào skipped.
      - File đã ở đúng version đó → bỏ qua (no-op).

    Trả về (commit_mới, số_file_đã_khôi_phục, số_file_bỏ_qua).
    """
    new_commit = create_commit(
        db,
        repo,
        restorer,
        commit_message or f"Restored repository to commit #{commit.id}",
    )

    # Snapshot: file_id -> version thuộc commit đó.
    # Nếu một file có nhiều version trong cùng commit (hiếm), lấy version cao nhất.
    versions = db.scalars(
        select(FileVersion)
        .where(FileVersion.commit_id == commit.id)
        .order_by(FileVersion.version_number.asc())
    ).all()
    snapshot: dict[int, FileVersion] = {}
    for v in versions:
        snapshot[v.file_id] = v  # version cao nhất ghi đè các version trước

    restored = 0
    skipped_deleted = 0

    for file_id, target_version in snapshot.items():
        file_record = db.scalar(
            select(File).where(
                File.id == file_id,
                File.repository_id == repo.id,
            )
        )
        if file_record is None:
            # File đã bị xóa cứng khỏi repo — không thể khôi phục
            skipped_deleted += 1
            continue

        # Đã đúng trạng thái → không tạo version thừa
        if (
            file_record.current_version == target_version.version_number
            and target_version.is_current
        ):
            restored += 1
            continue

        next_version = file_record.current_version + 1

        # Bỏ flag is_current của version hiện tại
        old_current = db.scalars(
            select(FileVersion).where(
                FileVersion.file_id == file_record.id,
                FileVersion.is_current == True,  # noqa: E712
            )
        ).all()
        for v in old_current:
            v.is_current = False

        restore_version_row = FileVersion(
            file_id=file_record.id,
            version_number=next_version,
            s3_key=target_version.s3_key,
            file_size=target_version.file_size,
            content_type=target_version.content_type,
            commit_message=(
                f"Restored to version {target_version.version_number} "
                f"(commit #{commit.id})"
            ),
            restored_from_version=target_version.version_number,
            uploaded_by=restorer.id,
            is_current=True,
            commit_id=new_commit.id,
        )
        db.add(restore_version_row)

        file_record.s3_key = target_version.s3_key
        file_record.file_size = target_version.file_size
        file_record.content_type = target_version.content_type
        file_record.current_version = next_version

        restored += 1

    db.commit()
    db.refresh(new_commit)
    return new_commit, restored, skipped_deleted
