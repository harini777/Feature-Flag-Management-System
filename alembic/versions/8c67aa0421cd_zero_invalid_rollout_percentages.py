"""Convert legacy non-numeric rollout values to zero percent."""
from alembic import op

revision = "8c67aa0421cd"
down_revision = "71456c2d9f30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE targeting_rules SET value = '0'
        WHERE attribute = 'rollout_percentage'
          AND value !~ '^[[:space:]]*[+-]?[0-9]+[[:space:]]*$'
    """)


def downgrade() -> None:
    # The original malformed values cannot be recovered from zero.
    pass
