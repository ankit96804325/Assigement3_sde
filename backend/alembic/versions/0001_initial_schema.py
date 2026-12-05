"""Initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-05
"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy.orm import Session

from app.core.database import Base, ensure_fts5_table
import app.models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    session = Session(bind=bind)
    try:
        ensure_fts5_table(session)
    finally:
        session.close()


def downgrade() -> None:
    bind = op.get_bind()
    op.execute("DROP TABLE IF EXISTS document_chunks_fts")
    Base.metadata.drop_all(bind=bind)
