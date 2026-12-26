"""Persist user accounts, password session versions, and preferences."""

from alembic import op
import sqlalchemy as sa


revision = "71456c2d9f30"
down_revision = "3a62bd31d904"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("flag_change_notifications", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.alter_column("audit_log", "performed_by", existing_type=sa.String(100), type_=sa.String(254))
    op.alter_column("flag_versions", "changed_by", existing_type=sa.String(100), type_=sa.String(254))


def downgrade() -> None:
    op.alter_column("flag_versions", "changed_by", existing_type=sa.String(254), type_=sa.String(100))
    op.alter_column("audit_log", "performed_by", existing_type=sa.String(254), type_=sa.String(100))
    op.drop_table("users")
