"""Idioma: padrão em Administração > Configurações, escolha de cada pessoa e tela de login."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth.dependencies import get_usuario_atual
from auth.permissions import require_permission
from core.locale_settings import default_locale, save_default_locale, save_user_locale
from database import SessionLocal
from schemas.locale import (
    DefaultLocaleRequest,
    DefaultLocaleResponse,
    UserLocaleRequest,
    UserLocaleResponse,
)

router = APIRouter(tags=["Idioma"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/auth/locale", response_model=DefaultLocaleResponse)
def idioma_da_tela_de_login(db: Session = Depends(get_db)):
    """Público: a tela de login precisa do idioma antes de alguém entrar."""

    return {"default_locale": default_locale(db)}


@router.put("/auth/me/locale", response_model=UserLocaleResponse)
def salvar_meu_idioma(
    request: UserLocaleRequest,
    usuario=Depends(get_usuario_atual),
    db: Session = Depends(get_db),
):
    save_user_locale(db, usuario, request.locale)
    return {"locale": request.locale, "default_locale": default_locale(db)}


@router.get("/settings/locale", response_model=DefaultLocaleResponse)
def ler_idioma_padrao(
    _usuario=Depends(require_permission("Settings", "view")),
    db: Session = Depends(get_db),
):
    return {"default_locale": default_locale(db)}


@router.put("/settings/locale", response_model=DefaultLocaleResponse)
def salvar_idioma_padrao(
    request: DefaultLocaleRequest,
    usuario=Depends(require_permission("Settings", "manage")),
    db: Session = Depends(get_db),
):
    save_default_locale(db, usuario, request.default_locale)
    return {"default_locale": request.default_locale}
