from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.file import File
from app.models.folder import Folder
from app.models.repository import Repository
from app.models.user import User
from app.schemas.folder import FileInTree, FolderTreeNode, RepoTreeResponse


# ---------------------------------------------------------------------------
# Tạo folder
# ---------------------------------------------------------------------------

def create_folder(
    db: Session,
    repo: Repository,
    creator: User,
    name: str,
    parent_id: int | None,
) -> Folder:
    """
    Tạo folder mới trong repo.
    - parent_id = None → folder gốc (path = name)
    - parent_id = X    → sub-folder (path = parent.path + "/" + name)

    Raise LookupError  : parent_id không thuộc repo này.
    Raise ValueError   : path đã tồn tại trong repo.
    """
    if parent_id is not None:
        parent = db.scalar(
            select(Folder).where(
                Folder.id == parent_id,
                Folder.repository_id == repo.id,
            )
        )
        if parent is None:
            raise LookupError("Parent folder not found in this repository")
        path = f"{parent.path}/{name}"
    else:
        path = name

    # Kiểm tra trùng path trong repo
    existing = db.scalar(
        select(Folder).where(
            Folder.repository_id == repo.id,
            Folder.path == path,
        )
    )
    if existing:
        raise ValueError(f"Folder '{path}' already exists in this repository")

    folder = Folder(
        name=name,
        path=path,
        repository_id=repo.id,
        parent_id=parent_id,
        created_by=creator.id,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


# ---------------------------------------------------------------------------
# Lấy folder
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Danh sách folder phẳng (toàn bộ repo)
# ---------------------------------------------------------------------------

def list_folders(db: Session, repo: Repository) -> list[Folder]:
    return list(
        db.scalars(
            select(Folder)
            .where(Folder.repository_id == repo.id)
            .order_by(Folder.path)
        ).all()
    )


# ---------------------------------------------------------------------------
# Cây thư mục — kèm file trong từng node
# ---------------------------------------------------------------------------

def get_folder_tree(db: Session, repo: Repository) -> RepoTreeResponse:
    """
    Trả về toàn bộ cây của repo:
    - root_files : file không thuộc folder nào
    - folders    : folder gốc, mỗi node chứa đệ quy children + files
    """
    # Lấy tất cả folders và files trong 2 query
    all_folders = list(
        db.scalars(
            select(Folder)
            .where(Folder.repository_id == repo.id)
            .order_by(Folder.path)
        ).all()
    )
    all_files = list(
        db.scalars(
            select(File)
            .where(File.repository_id == repo.id)
            .order_by(File.filename)
        ).all()
    )

    # Nhóm file theo folder_id
    files_by_folder: dict[int | None, list[FileInTree]] = {}
    for f in all_files:
        key = f.folder_id  # None = root
        files_by_folder.setdefault(key, []).append(
            FileInTree(
                id=f.id,
                filename=f.filename,
                file_size=f.file_size,
                content_type=f.content_type,
                current_version=f.current_version,
                uploaded_by=f.uploaded_by,
                updated_at=f.updated_at,
            )
        )

    # Build folder nodes kèm files của chính folder đó
    nodes: dict[int, FolderTreeNode] = {
        folder.id: FolderTreeNode(
            id=folder.id,
            name=folder.name,
            path=folder.path,
            parent_id=folder.parent_id,
            children=[],
            files=files_by_folder.get(folder.id, []),
        )
        for folder in all_folders
    }

    # Ghép cây
    roots: list[FolderTreeNode] = []
    for folder in all_folders:
        node = nodes[folder.id]
        if folder.parent_id is None:
            roots.append(node)
        else:
            parent_node = nodes.get(folder.parent_id)
            if parent_node:
                parent_node.children.append(node)

    return RepoTreeResponse(
        root_files=files_by_folder.get(None, []),
        folders=roots,
    )


# ---------------------------------------------------------------------------
# Rename folder (cập nhật path của chính nó + toàn bộ descendants)
# ---------------------------------------------------------------------------

def rename_folder(
    db: Session,
    repo: Repository,
    folder: Folder,
    new_name: str,
) -> Folder:
    """
    Đổi tên folder. Cập nhật path của folder và tất cả con cháu.

    Raise ValueError : path mới đã tồn tại trong repo.
    """
    if folder.parent_id is not None:
        parent = db.scalar(
            select(Folder).where(Folder.id == folder.parent_id)
        )
        new_path = f"{parent.path}/{new_name}"
    else:
        new_path = new_name

    # Kiểm tra trùng path mới
    conflict = db.scalar(
        select(Folder).where(
            Folder.repository_id == repo.id,
            Folder.path == new_path,
            Folder.id != folder.id,
        )
    )
    if conflict:
        raise ValueError(f"Folder '{new_path}' already exists in this repository")

    old_path = folder.path
    _update_paths_recursive(db, folder, old_path, new_path)

    folder.name = new_name
    folder.path = new_path

    db.commit()
    db.refresh(folder)
    return folder


def _update_paths_recursive(
    db: Session,
    folder: Folder,
    old_prefix: str,
    new_prefix: str,
) -> None:
    """Cập nhật path cho tất cả descendants."""
    descendants = db.scalars(
        select(Folder).where(
            Folder.repository_id == folder.repository_id,
            Folder.path.like(f"{old_prefix}/%"),
        )
    ).all()
    for d in descendants:
        d.path = new_prefix + d.path[len(old_prefix):]


# ---------------------------------------------------------------------------
# Xóa folder
# ---------------------------------------------------------------------------

def delete_folder(db: Session, folder: Folder) -> None:
    """
    Xóa folder và toàn bộ nội dung bên trong (cascade).
    File S3 được xóa trước ở tầng API (gọi delete_file từng file),
    hoặc có thể dùng S3 lifecycle rule. Ở đây chỉ xóa DB records.
    """
    db.delete(folder)
    db.commit()
