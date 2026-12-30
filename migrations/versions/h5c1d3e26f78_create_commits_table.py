"""create commits table and file_versions.commit_id

Revision ID: h5c1d3e26f78
Revises: g4b0c2d15e67
Create Date: 2026-12-16 09:00:00.000000

Schema migration (Option B — commit model kiểu GitHub):
  1. Tạo bảng `commits` (id, repository_id, author_id, message, created_at).
  2. Thêm cột `file_versions.commit_id` (FK commits.id, nullable, index).
  3. Backfill: mỗi repo có lịch sử version tồn tại sẽ được tạo một commit
     tổng hợp "Imported history" và toàn bộ version cũ của repo đó được
     gán vào commit này — để timeline không bị trống sau nâng cấp.

Lưu ý: các câu lệnh UPDATE ... JOIN ... SET chỉ hợp lệ trên MySQL/MariaDB,
phù hợp với pattern các migration trước của dự án.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'h5c1d3e26f78'
down_revision: Union[str, Sequence[str], None] = 'g4b0c2d15e67'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Bảng commits
    op.create_table(
        'commits',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('repository_id', sa.BigInteger(), nullable=False),
        sa.Column('author_id', sa.BigInteger(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['repository_id'], ['repositories.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_commits_repository_id', 'commits', ['repository_id'])
    op.create_index('ix_commits_author_id', 'commits', ['author_id'])
    op.create_index('ix_commits_created_at', 'commits', ['created_at'])

    # 2. Cột commit_id trên file_versions
    op.add_column(
        'file_versions',
        sa.Column('commit_id', sa.BigInteger(), nullable=True),
    )
    op.create_index('ix_file_versions_commit_id', 'file_versions', ['commit_id'])
    op.create_foreign_key(
        'fk_file_versions_commit_id',
        'file_versions',
        'commits',
        ['commit_id'],
        ['id'],
        ondelete='SET NULL',
    )

    # 3. Backfill: 1 commit tổng hợp cho mỗi repo đã có lịch sử version
    op.execute(sa.text("""
        INSERT INTO commits (repository_id, author_id, message, created_at)
        SELECT DISTINCT f.repository_id, NULL, 'Imported history', NOW()
        FROM files f
        JOIN file_versions fv ON fv.file_id = f.id
    """))

    op.execute(sa.text("""
        UPDATE file_versions fv
        JOIN files f ON f.id = fv.file_id
        JOIN commits c ON c.repository_id = f.repository_id
        SET fv.commit_id = c.id
        WHERE fv.commit_id IS NULL
    """))


def downgrade() -> None:
    op.drop_constraint('fk_file_versions_commit_id', 'file_versions', type_='foreignkey')
    op.drop_index('ix_file_versions_commit_id', 'file_versions')
    op.drop_column('file_versions', 'commit_id')
    op.drop_index('ix_commits_created_at', 'commits')
    op.drop_index('ix_commits_author_id', 'commits')
    op.drop_index('ix_commits_repository_id', 'commits')
    op.drop_table('commits')
