"""Store complete flag versions for rollback."""

from alembic import op
import sqlalchemy as sa


revision = "3a62bd31d904"
down_revision = "5b8a9c1742de"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("flag_versions", sa.Column("previous_snapshot", sa.JSON(), nullable=True))
    op.add_column("flag_versions", sa.Column("snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("flag_versions", "snapshot")
    op.drop_column("flag_versions", "previous_snapshot")
