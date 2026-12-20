"""Idioma da ferramenta: o padrão da empresa e a escolha de cada pessoa."""

from datetime import datetime

from sqlalchemy.orm import Session

from models import LocaleSettings, User

DEFAULT_LOCALE = "pt-BR"
SUPPORTED_LOCALES = ("pt-BR", "en")


def default_locale(db: Session) -> str:
    row = db.get(LocaleSettings, 1)
    return row.default_locale if row and row.default_locale in SUPPORTED_LOCALES else DEFAULT_LOCALE


def user_locale(user: User) -> str | None:
    return user.locale if user.locale in SUPPORTED_LOCALES else None


def effective_locale(db: Session, user: User) -> str:
    return user_locale(user) or default_locale(db)


def save_default_locale(db: Session, actor: User, locale: str) -> None:
    row = db.get(LocaleSettings, 1)
    if row is None:
        row = LocaleSettings(id=1)
        db.add(row)
    row.default_locale = locale
    row.updated_at = datetime.utcnow()
    row.updated_by = actor.id
    db.commit()


def save_user_locale(db: Session, user: User, locale: str | None) -> None:
    # ``user`` vem da sessão da autenticação; grava pela sessão desta rota.
    db.query(User).filter(User.id == user.id).update({User.locale: locale})
    db.commit()
