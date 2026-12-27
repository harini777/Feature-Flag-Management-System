from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.base import Base


class Flag(Base):
    __tablename__ = "feature_flags"
    __table_args__ = (
        UniqueConstraint("environment_id", "key", name="uq_feature_flags_environment_key"),
        CheckConstraint("type = 'boolean'", name="ck_feature_flags_boolean_type"),
    )

    id = Column(Integer, primary_key=True, index=True)

    environment_id = Column(
        Integer,
        ForeignKey("environments.id"),
        nullable=False,
        index=True
    )

    key = Column(
        String(100),
        nullable=False,
        index=True
    )

    type = Column(String(20), nullable=False)

    default_value = Column(String(255))

    enabled = Column(Boolean, default=False)

    description = Column(Text)

    owner_team = Column(String(100))

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
