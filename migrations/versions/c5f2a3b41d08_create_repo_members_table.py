"""create repo_members table

Revision ID: c5f2a3b41d08
Revises: b8d4e1f30c92
Create Date: 2026-11-18 20:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c5f2a3b41d08'
down_revision: Union[str, Sequence[str], None] = 'b8d4e1f30c92'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'repo_members',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('repository_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column(
            'status',
            sa.String(length=20),
            server_default='pending',
            nullable=False,
            comment='pending | active'
        ),
        sa.Column(
            'invited_at',
            sa.DateTime(),
            server_default=sa.text('now()'),
            nullable=False
        ),
        sa.Column(
            'joined_at',
            sa.DateTime(),
            nullable=True,
            comment='Thời điểm chấp nhận lời mời'
        ),
        sa.ForeignKeyConstraint(
            ['repository_id'], ['repositories.id'],
            ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'],
            ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'repository_id', 'user_id',
            name='uq_repo_members_repo_user'
        )
    )
    op.create_index(
        op.f('ix_repo_members_repository_id'),
        'repo_members', ['repository_id'],
        unique=False
    )
    op.create_index(
        op.f('ix_repo_members_user_id'),
        'repo_members', ['user_id'],
        unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_repo_members_user_id'), table_name='repo_members')
    op.drop_index(op.f('ix_repo_members_repository_id'), table_name='repo_members')
    op.drop_table('repo_members')
