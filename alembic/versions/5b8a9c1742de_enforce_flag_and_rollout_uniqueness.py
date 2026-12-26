"""Enforce one flag key per environment and one rollout per flag."""

from alembic import op
import sqlalchemy as sa


revision = "5b8a9c1742de"
down_revision = "b23430f288d8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE feature_flags, targeting_rules IN SHARE ROW EXCLUSIVE MODE")
    # Keep all flags and their dependent rows. The oldest flag retains the original key.
    op.execute("""
        DO $$
        DECLARE
            duplicate record;
            suffix text;
            candidate text;
            attempt integer;
        BEGIN
            FOR duplicate IN
                SELECT id, environment_id, key
                FROM (
                    SELECT id, environment_id, key,
                           row_number() OVER (
                               PARTITION BY environment_id, key ORDER BY id
                           ) AS position
                    FROM feature_flags
                ) AS ranked
                WHERE position > 1
                ORDER BY id
            LOOP
                attempt := 0;
                LOOP
                    suffix := '-duplicate-' || duplicate.id;
                    IF attempt > 0 THEN
                        suffix := suffix || '-' || attempt;
                    END IF;
                    candidate := left(duplicate.key, 100 - length(suffix)) || suffix;
                    EXIT WHEN NOT EXISTS (
                        SELECT 1 FROM feature_flags
                        WHERE environment_id = duplicate.environment_id AND key = candidate
                    );
                    attempt := attempt + 1;
                END LOOP;
                UPDATE feature_flags SET key = candidate WHERE id = duplicate.id;
            END LOOP;
        END $$;
    """)
    # Evaluation already uses the lowest-ID percentage rule when several exist.
    op.execute("""
        DELETE FROM targeting_rules
        WHERE attribute = 'rollout_percentage'
          AND id NOT IN (
              SELECT min(id) FROM targeting_rules
              WHERE attribute = 'rollout_percentage'
              GROUP BY flag_id
          );
    """)
    op.create_unique_constraint(
        "uq_feature_flags_environment_key", "feature_flags", ["environment_id", "key"],
    )
    op.create_index(
        "uq_targeting_rules_rollout_per_flag",
        "targeting_rules",
        ["flag_id"],
        unique=True,
        postgresql_where=sa.text("attribute = 'rollout_percentage'"),
    )


def downgrade() -> None:
    op.drop_index("uq_targeting_rules_rollout_per_flag", table_name="targeting_rules")
    op.drop_constraint("uq_feature_flags_environment_key", "feature_flags", type_="unique")
