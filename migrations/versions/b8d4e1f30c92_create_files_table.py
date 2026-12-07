"""create files table

Revision ID: b8d4e1f30c92
Revises: a3c7f2e91b05
Create Date: 2026-11-18 16:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b8d4e1f30c92'
down_revision: Union[str, Sequence[str], None] = 'a3c7f2e91b05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'files',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('s3_key', sa.String(length=512), nullable=False,
                  comment='Đường dẫn file trên S3: repos/{repo_id}/{filename}'),
        sa.Column('file_size', sa.BigInteger(), nullable=False,
                  comment='Kích thước file (bytes)'),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('repository_id', sa.BigInteger(), nullable=False),
        sa.Column('uploaded_by', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['repository_id'], ['repositories.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_files_s3_key'), 'files', ['s3_key'], unique=True)
    op.create_index(op.f('ix_files_repository_id'), 'files', ['repository_id'], unique=False)
    op.create_index(op.f('ix_files_uploaded_by'), 'files', ['uploaded_by'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_files_uploaded_by'), table_name='files')
    op.drop_index(op.f('ix_files_repository_id'), table_name='files')
    op.drop_index(op.f('ix_files_s3_key'), table_name='files')
    op.drop_table('files')
