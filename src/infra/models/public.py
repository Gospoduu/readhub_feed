from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    UniqueConstraint,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, SMALLINT


metadata = MetaData()


excerpts = Table(
    'excerpts',
    metadata,

    Column(
        'id',
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text('gen_random_uuid()'),
    ),
    Column('book_id', PGUUID(as_uuid=True), nullable=False),
    Column('chapter_id', PGUUID(as_uuid=True), nullable=False),
    Column('text', Text, nullable=False),
    Column(
        'created_at',
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),

    CheckConstraint(
        'char_length(text) BETWEEN 1 AND 2000',
        name='ck_excerpts_text_length',
    ),
)

Index(
    'ix_excerpts_feed',
    excerpts.c.created_at.desc(),
    excerpts.c.id.desc(),
)

reactions = Table(
    'reactions',
    metadata,
    Column(
        'id',
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text('gen_random_uuid()'),
    ),
    Column(
        'excerpt_id',
        PGUUID(as_uuid=True),
        ForeignKey('excerpts.id', ondelete='CASCADE'),
        nullable=False,
    ),
    Column('user_id', PGUUID(as_uuid=True), nullable=False),
    Column('reaction', SMALLINT, nullable=False),
    Column(
        'created_at',
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint('excerpt_id', 'user_id', name='uq_reactions_excerpt_user'),
    CheckConstraint(
        'reaction IN (-1, 0, 1)',
        name='ck_excerpt_reactions_reaction',
    ),
)