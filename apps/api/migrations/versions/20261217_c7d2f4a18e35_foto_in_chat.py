"""foto in chat: immagine allegata ai messaggi

Revision ID: c7d2f4a18e35
Revises: a51c0e7d9b20
Create Date: 2026-12-17 19:20:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d2f4a18e35"
down_revision: str | None = "a51c0e7d9b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("image_name", sa.String(length=64), nullable=True))
    op.add_column("messages", sa.Column("image_scene", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "image_scene")
    op.drop_column("messages", "image_name")
