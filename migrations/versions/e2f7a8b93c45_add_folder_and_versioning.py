"""add folder_id and current_version to files, create file_versions table

Revision ID: e2f7a8b93c45
Revises: d1e5f6a72b34
Create Date: 2026-11-19 09:30:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e2f7a8b93c45'
down_revision: Union[str, Sequence[str], None] = 'd1e5f6a72b34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Thêm folder_id và current_version vào bảng files
    op.add_column(
        'files',
        sa.Column(
            'folder_id',
            sa.BigInteger(),
            sa.ForeignKey('folders.id', ondelete='CASCADE'),
            nullable=True,
            comment='NULL = nằm ở root repo',
        )
    )
    op.add_column(
        'files',
        sa.Column(
            'current_version',
            sa.Integer(),
            nullable=False,
            server_default='1',
            comment='Số thứ tự version hiện tại',
        )
    )
    # Mở rộng s3_key từ 512 lên 767 để chứa path dài hơn, giữ trong giới hạn MySQL unique index (767×4=3068 < 3072)
    op.alter_column(
        'files', 's3_key',
        existing_type=sa.String(length=512),
        type_=sa.String(length=767),
        existing_nullable=False,
    )
    op.create_index(op.f('ix_files_folder_id'), 'files', ['folder_id'], unique=False)

    # 2. Tạo bảng file_versions
    op.create_table(
        'file_versions',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('file_id', sa.BigInteger(), nullable=False,
                  comment='Trỏ về file gốc trong bảng files'),
        sa.Column('version_number', sa.Integer(), nullable=False,
                  comment='Số thứ tự version, bắt đầu từ 1'),
        sa.Column('s3_key', sa.String(length=767), nullable=False,
                  comment='S3 key riêng của version này'),
        sa.Column('file_size', sa.BigInteger(), nullable=False,
                  comment='Kích thước (bytes) của version này'),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('commit_message', sa.Text(), nullable=True,
                  comment='Mô tả thay đổi, tùy chọn'),
        sa.Column('uploaded_by', sa.BigInteger(), nullable=True),
        sa.Column('is_current', sa.Boolean(), server_default='0', nullable=False,
                  comment='True nếu đây là version hiện tại của file'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['file_id'], ['files.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('s3_key', name='uq_file_versions_s3_key'),
    )
    op.create_index(op.f('ix_file_versions_file_id'), 'file_versions', ['file_id'], unique=False)
    op.create_index(op.f('ix_file_versions_uploaded_by'), 'file_versions', ['uploaded_by'], unique=False)
    op.create_index(op.f('ix_file_versions_s3_key'), 'file_versions', ['s3_key'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_file_versions_s3_key'), table_name='file_versions')
    op.drop_index(op.f('ix_file_versions_uploaded_by'), table_name='file_versions')
    op.drop_index(op.f('ix_file_versions_file_id'), table_name='file_versions')
    op.drop_table('file_versions')

    op.drop_index(op.f('ix_files_folder_id'), table_name='files')
    op.drop_column('files', 'current_version')
    op.drop_column('files', 'folder_id')
    op.alter_column(
        'files', 's3_key',
        existing_type=sa.String(length=767),
        type_=sa.String(length=512),
        existing_nullable=False,
    )
