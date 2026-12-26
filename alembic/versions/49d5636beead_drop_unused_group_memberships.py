"""Remove the unused membership table when it is empty."""
import sqlalchemy as sa
from alembic import op

revision = "49d5636beead"
down_revision = "8c67aa0421cd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE user_group_memberships IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM user_group_memberships) THEN
                RAISE EXCEPTION 'user_group_memberships contains data; review it before removal';
            END IF;
        END $$;
    """)
    op.drop_table("user_group_memberships")


def downgrade() -> None:
    op.create_table(
        "user_group_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(100), nullable=False),
        sa.Column("group_name", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_user_group_memberships_id", "user_group_memberships", ["id"])
