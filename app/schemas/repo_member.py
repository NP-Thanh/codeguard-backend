from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InviteMemberRequest(BaseModel):
    username: str


class MemberInfo(BaseModel):
    """Thông tin rút gọn của user trong danh sách thành viên."""
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class RepoMemberResponse(BaseModel):
    """Trả về khi invite hoặc list thành viên."""
    id: int
    repository_id: int
    user: MemberInfo
    status: str
    invited_at: datetime
    joined_at: datetime | None

    model_config = ConfigDict(from_attributes=True)
