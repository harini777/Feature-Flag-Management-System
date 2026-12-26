from sqlalchemy import Column, ForeignKey, Index, Integer, String, text

from app.database.base import Base


class TargetingRule(Base):
    __tablename__ = "targeting_rules"
    __table_args__ = (
        Index(
            "uq_targeting_rules_rollout_per_flag",
            "flag_id",
            unique=True,
            postgresql_where=text("attribute = 'rollout_percentage'"),
            sqlite_where=text("attribute = 'rollout_percentage'"),
        ),
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True, index=True)

    flag_id = Column(
        Integer,
        ForeignKey("feature_flags.id"),
        nullable=False
    )

    attribute = Column(String(100), nullable=False)

    operator = Column(String(50), nullable=False)

    value = Column(String(255), nullable=False)
