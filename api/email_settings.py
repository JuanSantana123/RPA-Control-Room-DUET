"""Administração > Configurações > E-mail (regras em mailer/service.py)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth.permissions import require_permission, usuario_tem_permissao
from database import SessionLocal
from mailer.service import is_ready, save_settings, send_test, settings_view
from schemas.email_settings import (
    EmailSettingsRequest,
    EmailSettingsResponse,
    EmailStatusResponse,
    EmailTestRequest,
    EmailTestResponse,
)

router = APIRouter(prefix="/settings/email", tags=["Configurações"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _can_use_vault(usuario, db: Session) -> bool:
    return usuario_tem_permissao(usuario, db, "Vault", "view")


@router.get("", response_model=EmailSettingsResponse)
def ler_configuracao(usuario=Depends(require_permission("Settings", "view")), db: Session = Depends(get_db)):
    pode_escolher = usuario_tem_permissao(usuario, db, "Settings", "manage") and _can_use_vault(usuario, db)
    return settings_view(db, include_credentials=pode_escolher)


@router.put("", response_model=EmailSettingsResponse)
def salvar_configuracao(
    request: EmailSettingsRequest,
    usuario=Depends(require_permission("Settings", "manage")),
    db: Session = Depends(get_db),
):
    return save_settings(db, usuario, request, can_use_vault=_can_use_vault(usuario, db))


@router.post("/test", response_model=EmailTestResponse)
def testar_envio(
    request: EmailTestRequest,
    usuario=Depends(require_permission("Settings", "manage")),
    db: Session = Depends(get_db),
):
    return send_test(db, usuario, request.to)


@router.get("/status", response_model=EmailStatusResponse)
def situacao_do_envio(_usuario=Depends(require_permission("Users", "view")), db: Session = Depends(get_db)):
    """Diz à tela de Usuários se o código por e-mail já pode ser escolhido."""

    return {"ready": is_ready(db)}
