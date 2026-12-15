"""alter file_versions: drop unique on s3_key, add restored_from_version

Revision ID: f3a9b1c04d56
Revises: e2f7a8b93c45
Create Date: 2026-11-19 10:00:00.000000

Lý do:
- s3_key không còn UNIQUE vì restore tái dùng s3_key của version gốc.
  Index thường vẫn giữ để query nhanh.
- Thêm cột restored_from_version để lịch sử hiển thị rõ "restore từ v{n}".
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f3a9b1c04d56'
down_revision: Union[str, Sequence[str], None] = 'e2f7a8b93c45'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Xóa unique index trên s3_key (giữ lại index thường)
    op.drop_index('ix_file_versions_s3_key', table_name='file_versions')
    op.drop_index('uq_file_versions_s3_key', table_name='file_versions')

    # Tạo lại index thường (không unique)
    op.create_index('ix_file_versions_s3_key', 'file_versions', ['s3_key'], unique=False)

    # 2. Thêm cột restored_from_version
    op.add_column(
        'file_versions',
        sa.Column(
            'restored_from_version',
            sa.Integer(),
            nullable=True,
            comment='Nếu là restore, lưu version_number gốc được restore về',
        )
    )


def downgrade() -> None:
    op.drop_column('file_versions', 'restored_from_version')

    op.drop_index('ix_file_versions_s3_key', table_name='file_versions')
    op.create_index('ix_file_versions_s3_key', 'file_versions', ['s3_key'], unique=True)
    op.create_index('uq_file_versions_s3_key', 'file_versions', ['s3_key'], unique=True)
