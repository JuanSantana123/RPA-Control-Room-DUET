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


def _pode(usuario, db: Session, recurso: str, acao: str) -> bool:
    return usuario_tem_permissao(usuario, db, recurso, acao)


@router.get("", response_model=EmailSettingsResponse)
def ler_configuracao(usuario=Depends(require_permission("Settings", "view")), db: Session = Depends(get_db)):
    gerencia = _pode(usuario, db, "Settings", "manage")
    return settings_view(
        db,
        include_credentials=gerencia and _pode(usuario, db, "Vault", "view"),
        include_variables=gerencia and _pode(usuario, db, "Variables", "view"),
    )


@router.put("", response_model=EmailSettingsResponse)
def salvar_configuracao(
    request: EmailSettingsRequest,
    usuario=Depends(require_permission("Settings", "manage")),
    db: Session = Depends(get_db),
):
    return save_settings(
        db, usuario, request,
        can_use_vault=_pode(usuario, db, "Vault", "view"),
        can_use_variables=_pode(usuario, db, "Variables", "view"),
        can_reveal_variables=_pode(usuario, db, "Variables", "reveal"),
    )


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
