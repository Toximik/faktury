"""user.session_key: random permanent subject for session tokens

Revision ID: 0002_user_session_key
Revises: 0001_baseline
"""
from __future__ import annotations

from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = '0002_user_session_key'
down_revision: Union[str, None] = '0001_baseline'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    # A legacy database adopted at the baseline may have been created from the
    # current models and already have the column.
    if "session_key" in {c["name"] for c in sa.inspect(bind).get_columns("user")}:
        return
    op.add_column("user", sa.Column("session_key", sa.String(length=32), nullable=True))
    user = sa.table("user", sa.column("id", sa.Integer), sa.column("session_key", sa.String))
    for (user_id,) in bind.execute(sa.select(user.c.id)).all():
        bind.execute(user.update().where(user.c.id == user_id).values(session_key=uuid4().hex))
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.alter_column("session_key", existing_type=sa.String(length=32), nullable=False)
        batch_op.create_index(batch_op.f("ix_user_session_key"), ["session_key"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_session_key"))
        batch_op.drop_column("session_key")
