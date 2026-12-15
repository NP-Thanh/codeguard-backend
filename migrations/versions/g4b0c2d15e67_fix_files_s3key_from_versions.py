"""fix files.s3_key: sync from file_versions where is_current=true

Revision ID: g4b0c2d15e67
Revises: f3a9b1c04d56
Create Date: 2026-12-15 10:00:00.000000

Data migration: cập nhật files.s3_key từ canonical key ảo
(repos/{repo_id}/{folder}/{filename}) về đúng version key thực
(repos/{repo_id}/{folder}/versions/{n}/{filename}) bằng cách JOIN
với file_versions WHERE is_current = TRUE.

Chỉ cần chạy 1 lần. Safe to re-run vì UPDATE chỉ ảnh hưởng các row
mà s3_key KHÔNG khớp với version key hiện tại.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'g4b0c2d15e67'
down_revision: Union[str, Sequence[str], None] = 'f3a9b1c04d56'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Cập nhật files.s3_key = s3_key của FileVersion is_current=True
    # cho tất cả file mà s3_key hiện tại KHÔNG chứa '/versions/'
    op.execute(sa.text("""
        UPDATE files f
        JOIN file_versions fv
            ON fv.file_id = f.id
            AND fv.is_current = TRUE
        SET f.s3_key = fv.s3_key
        WHERE f.s3_key NOT LIKE '%/versions/%'
    """))


def downgrade() -> None:
    # Không thể rollback data migration này một cách an toàn
    pass
