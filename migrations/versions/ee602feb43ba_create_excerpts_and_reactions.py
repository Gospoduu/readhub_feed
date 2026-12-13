"""create excerpts and reactions

Revision ID: ee602feb43ba
Revises: 
Create Date: 2026-12-13 04:09:59.314111

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'ee602feb43ba'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'excerpts',
        sa.Column(
            'id',
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text('gen_random_uuid()'),
        ),
        sa.Column('book_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('chapter_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            'char_length(text) BETWEEN 1 AND 2000',
            name='ck_excerpts_text_length',
        ),
    )
    op.create_index(
        'ix_excerpts_feed',
        'excerpts',
        [sa.text('created_at DESC'), sa.text('id DESC')],
    )

    op.create_table(
        'reactions',
        sa.Column(
            'id',
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text('gen_random_uuid()'),
        ),
        sa.Column(
            'excerpt_id',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('excerpts.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('reaction', sa.SmallInteger(), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            'excerpt_id',
            'user_id',
            name='uq_reactions_excerpt_user',
        ),
        sa.CheckConstraint(
            'reaction IN (-1, 1)',
            name='ck_excerpt_reactions_reaction',
        ),
    )


def downgrade() -> None:
    op.drop_table('reactions')
    op.drop_index('ix_excerpts_feed', table_name='excerpts')
    op.drop_table('excerpts')
