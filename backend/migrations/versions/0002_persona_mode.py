"""Add an explicit single-prompt mode without replacing saved persona text."""
from alembic import op
import sqlalchemy as sa

revision = "0002_persona_mode"
down_revision = "0001_native"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agents", sa.Column("prompt_mode", sa.Text(), nullable=False, server_default="structured"))


def downgrade():
    raise RuntimeError("Restore a backup to remove persona configuration; automatic deletion is disabled")
