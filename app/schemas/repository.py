from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RepositoryCreate(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r'^[a-zA-Z0-9_.-]+$',
        description="Chỉ cho phép chữ cái, số, dấu gạch dưới, dấu chấm, dấu gạch ngang"
    )
    description: str | None = Field(default=None, max_length=500)
    is_private: bool = Field(default=False)


class RepositoryUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    is_private: bool | None = None


class OwnerInfo(BaseModel):
    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class RepositoryResponse(BaseModel):
    id: int
    name: str
    description: str | None
    is_private: bool
    owner_id: int
    owner: OwnerInfo
    member_count: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RepositoryListResponse(BaseModel):
    id: int
    name: str
    description: str | None
    is_private: bool
    owner_id: int
    owner: OwnerInfo
    member_count: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
