"""Idioma padrão da ferramenta: uma linha só."""

from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String

from database import Base


class LocaleSettings(Base):
    __tablename__ = "locale_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_locale_settings_single_row"),)

    id = Column(Integer, primary_key=True, autoincrement=False, default=1)
    default_locale = Column(String(16), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
