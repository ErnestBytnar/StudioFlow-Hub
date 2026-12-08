"""transitions and picture effects on reels (ADR 0007 §3)

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reels") as b:
        b.add_column(sa.Column("fx", sa.JSON, nullable=False, server_default="[]"))


def downgrade() -> None:
    with op.batch_alter_table("reels") as b:
        b.drop_column("fx")
