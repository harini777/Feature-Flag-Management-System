from sqlalchemy import Boolean, Column, Integer, String, true

from app.database.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    token_version = Column(Integer, nullable=False, server_default="0")
    flag_change_notifications = Column(Boolean, nullable=False, server_default=true())
