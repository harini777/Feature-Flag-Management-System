"""Normalize legacy flag types and version snapshots to boolean."""
from alembic import op

revision = "93c58a7f2d10"
down_revision = "0e7ca9136bf2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE feature_flags, flag_versions IN SHARE ROW EXCLUSIVE MODE")
    op.execute("UPDATE feature_flags SET type = 'boolean' WHERE type <> 'boolean'")
    for column in ("snapshot", "previous_snapshot"):
        op.execute(f"""
            UPDATE flag_versions
            SET {column} = jsonb_set({column}::jsonb, '{{type}}', '"boolean"'::jsonb)::json
            WHERE {column}->>'type' <> 'boolean'
        """)
    op.create_check_constraint("ck_feature_flags_boolean_type", "feature_flags", "type = 'boolean'")


def downgrade() -> None:
    # Type normalization is permanent. Dropping the constraint permits legacy types again.
    op.drop_constraint("ck_feature_flags_boolean_type", "feature_flags", type_="check")
