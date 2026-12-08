"""variants of a reel's proposals: reroll, recipe, fingerprint (ADR 0007)

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reels") as b:
        b.add_column(sa.Column("variety", sa.JSON, nullable=False, server_default="{}"))


def downgrade() -> None:
    with op.batch_alter_table("reels") as b:
        b.drop_column("variety")
