from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------

class FolderCreate(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=255,
        pattern=r'^[^/\\:*?"<>|]+$',
        description="Tên thư mục, không được chứa ký tự đặc biệt như / \\ : * ? \" < > |",
    )
    parent_id: int | None = Field(
        default=None,
        description="ID folder cha. None = tạo ở root repo.",
    )


class FolderRename(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=255,
        pattern=r'^[^/\\:*?"<>|]+$',
        description="Tên mới của thư mục — tối đa 255 ký tự, không chứa / \\ : * ? \" < > |",
    )


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------

class CreatorInfo(BaseModel):
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class FolderResponse(BaseModel):
    id: int
    name: str
    path: str
    repository_id: int
    parent_id: int | None
    created_by: int | None
    creator: CreatorInfo | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Tree schemas
# ---------------------------------------------------------------------------

class FileInTree(BaseModel):
    """Thông tin tối giản của file, dùng trong cây thư mục."""
    id: int
    filename: str
    file_size: int
    content_type: str
    current_version: int
    uploaded_by: int | None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FolderTreeNode(BaseModel):
    """
    Node trong cây thư mục.
    - children : danh sách sub-folder (đệ quy)
    - files    : danh sách file nằm trực tiếp trong folder này
    """
    id: int
    name: str
    path: str
    parent_id: int | None
    children: list["FolderTreeNode"] = []
    files: list[FileInTree] = []

    model_config = ConfigDict(from_attributes=True)


class RepoTreeResponse(BaseModel):
    """
    Toàn bộ cây của một repo:
    - root_files  : file nằm thẳng ở root (không trong folder nào)
    - folders     : danh sách folder gốc, mỗi folder chứa đệ quy
    """
    root_files: list[FileInTree] = []
    folders: list[FolderTreeNode] = []


# Pydantic v2 cần rebuild sau khi khai báo đệ quy
FolderTreeNode.model_rebuild()
