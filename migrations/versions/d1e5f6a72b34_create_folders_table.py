"""create folders table

Revision ID: d1e5f6a72b34
Revises: c5f2a3b41d08
Create Date: 2026-11-19 09:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd1e5f6a72b34'
down_revision: Union[str, Sequence[str], None] = 'c5f2a3b41d08'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'folders',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False,
                  comment='Tên thư mục (chỉ phần cuối, không chứa "/")'),
        sa.Column('path', sa.String(length=500), nullable=False,
                  comment='Đường dẫn đầy đủ từ gốc repo, ví dụ "src/utils"'),
        sa.Column('repository_id', sa.BigInteger(), nullable=False),
        sa.Column('parent_id', sa.BigInteger(), nullable=True,
                  comment='NULL nghĩa là thư mục gốc của repo'),
        sa.Column('created_by', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['repository_id'], ['repositories.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_id'], ['folders.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('repository_id', 'path', name='uq_folders_repo_path'),
    )
    op.create_index(op.f('ix_folders_repository_id'), 'folders', ['repository_id'], unique=False)
    op.create_index(op.f('ix_folders_parent_id'), 'folders', ['parent_id'], unique=False)
    op.create_index(op.f('ix_folders_created_by'), 'folders', ['created_by'], unique=False)
    op.create_index(op.f('ix_folders_path'), 'folders', ['path'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_folders_path'), table_name='folders')
    op.drop_index(op.f('ix_folders_created_by'), table_name='folders')
    op.drop_index(op.f('ix_folders_parent_id'), table_name='folders')
    op.drop_index(op.f('ix_folders_repository_id'), table_name='folders')
    op.drop_table('folders')
