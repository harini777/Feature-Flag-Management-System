from sqlalchemy import Column, DateTime, String

from app.database.base import Base


class RevokedAccessToken(Base):
    __tablename__ = "revoked_access_tokens"

    id = Column(String(32), primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
