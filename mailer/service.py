"""Configuração do e-mail da ferramenta e envio de uma mensagem."""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from core.event_logger import log_event
from core.locale_settings import effective_locale
from mailer.transport import MailError, MailServer, send_mail
from models import EmailSettings, GlobalVariable, User, VaultCredential, VaultField
from schemas.email_settings import EmailSettingsRequest
from variables import service as variables_service
from variables.rules import normalize_name
from vault.credential_options import credential_options
from vault.crypto import criptografar, descriptografar

logger = logging.getLogger(__name__)

_COMPONENT = "mailer"
_SECRET_SCOPE = "email_settings:secret"
_NOT_CONFIGURED = "Configure o e-mail em Administração > Configurações > E-mail."
_PROTECTION_UNAVAILABLE = "Não foi possível usar a proteção de senhas deste servidor."

# Mudou o envio: precisa testar de novo.
_DELIVERY_FIELDS = (
    "host", "port", "security", "from_name", "from_address", "auth_mode", "username",
    "vault_credential_id", "vault_username_field", "vault_secret_field",
    "username_variable", "secret_variable", "oauth_token_url", "oauth_client_id", "oauth_scope",
)
# Para onde (e com que conta) o segredo vai: trocar pede o segredo de novo,
# para ninguém mandar uma senha guardada a outro servidor sem conhecê-la.
_SECRET_TARGET_FIELDS = ("host", "port", "security", "auth_mode", "username", "oauth_token_url", "oauth_client_id")


def get_settings(db: Session) -> EmailSettings | None:
    return db.get(EmailSettings, 1)


def is_ready(db: Session) -> bool:
    row = get_settings(db)
    return row is not None and row.tested_at is not None


def credential_in_use(db: Session, credential_id: int) -> bool:
    return db.query(EmailSettings.id).filter(EmailSettings.vault_credential_id == credential_id).first() is not None


def _variable_options(db: Session) -> list[dict]:
    rows = db.query(GlobalVariable.name, GlobalVariable.hidden).order_by(GlobalVariable.name_normalized)
    return [{"name": name, "hidden": bool(hidden)} for name, hidden in rows]


def settings_view(db: Session, *, include_credentials: bool, include_variables: bool) -> dict:
    """Configuração para a tela. O segredo nunca sai: só ``has_secret``."""

    row = get_settings(db) or EmailSettings(
        host="", port=587, security="starttls", from_name="SAVANNAZ", from_address="", auth_mode="password",
        username="", oauth_token_url="", oauth_client_id="", oauth_scope="",
        code_minutes=10, code_attempts=5, resend_seconds=60,
    )
    # A credencial escolhida pode ter sido apagada (FK vira NULL): o campo
    # continua gravado e a tela mostra que falta escolher.
    source = "credential" if row.vault_secret_field else "variable" if row.secret_variable else "typed"
    return {
        **{name: getattr(row, name) for name in (
            "host", "port", "security", "from_name", "from_address", "auth_mode", "username",
            "oauth_token_url", "oauth_client_id", "oauth_scope",
            "code_minutes", "code_attempts", "resend_seconds", "tested_at", "updated_at",
        )},
        "configured": row.id is not None,
        "ready": row.tested_at is not None,
        "secret_source": source,
        "has_secret": bool(row.secret_encrypted),
        "credential_id": row.vault_credential_id,
        "credential_username_field": row.vault_username_field,
        "credential_secret_field": row.vault_secret_field,
        "username_variable": row.username_variable,
        "secret_variable": row.secret_variable,
        "users_by_email": db.query(User.id).filter(User.second_factor == "email", User.is_active == 1).count(),
        "credentials": credential_options(db) if include_credentials else [],
        "variables": _variable_options(db) if include_variables else [],
    }


def _check_credential(db: Session, request: EmailSettingsRequest, can_use_vault: bool) -> None:
    if not can_use_vault:
        raise HTTPException(status_code=403, detail="Para usar uma credencial, você precisa ver o Cofre (Vault:view).")
    credential = db.get(VaultCredential, request.credential_id)
    if credential is None or credential.scope != "automation":
        raise HTTPException(status_code=422, detail="Esta credencial não existe mais. Escolha outra.")
    names = {name for (name,) in db.query(VaultField.name).filter(VaultField.credential_id == credential.id)}
    wanted = {request.credential_secret_field, request.credential_username_field} - {None, ""}
    if not wanted <= names:
        raise HTTPException(status_code=422, detail="Escolha campos que existem na credencial.")


def _check_variables(
    db: Session, request: EmailSettingsRequest, can_use_variables: bool, can_reveal_variables: bool,
) -> dict[str, str]:
    """Nome cadastrado de cada variável escolhida, pelo nome normalizado."""

    if not can_use_variables:
        raise HTTPException(status_code=403, detail="Para usar uma variável, você precisa ver as Variáveis (Variables:view).")
    wanted = {normalize_name(name) for name in (request.secret_variable, request.username_variable) if name}
    found = db.query(GlobalVariable).filter(GlobalVariable.name_normalized.in_(wanted)).all()
    if len(found) != len(wanted):
        raise HTTPException(status_code=422, detail="Esta variável não existe mais. Escolha outra.")
    # O valor vai para o servidor escolhido aqui: sem esta regra, apontar para
    # um servidor próprio revelaria uma variável escondida.
    if not can_reveal_variables and any(variable.hidden for variable in found):
        raise HTTPException(
            status_code=403, detail="Para usar uma variável escondida, você precisa poder revelar valores (Variables:reveal).",
        )
    return {variable.name_normalized: variable.name for variable in found}


def save_settings(
    db: Session, actor: User, request: EmailSettingsRequest, *,
    can_use_vault: bool, can_use_variables: bool, can_reveal_variables: bool,
) -> dict:
    row = db.query(EmailSettings).filter(EmailSettings.id == 1).with_for_update().one_or_none()
    signs_in = request.auth_mode != "none"
    from_credential = signs_in and request.secret_source == "credential"
    from_variable = signs_in and request.secret_source == "variable"
    oauth = request.auth_mode == "oauth"
    user_field = (request.credential_username_field or None) if from_credential else None
    user_variable = (request.username_variable or None) if from_variable else None
    values = {
        "host": request.host,
        "port": request.port,
        "security": request.security,
        "from_name": request.from_name,
        "from_address": request.from_address,
        "auth_mode": request.auth_mode,
        "username": (request.username or "") if signs_in and not user_field and not user_variable else "",
        "vault_credential_id": request.credential_id if from_credential else None,
        "vault_username_field": user_field,
        "vault_secret_field": request.credential_secret_field if from_credential else None,
        "username_variable": user_variable,
        "secret_variable": request.secret_variable if from_variable else None,
        "oauth_token_url": request.oauth_token_url if oauth else "",
        "oauth_client_id": request.oauth_client_id if oauth else "",
        "oauth_scope": request.oauth_scope if oauth else "",
    }
    changed = row is None or any(getattr(row, name) != values[name] for name in _DELIVERY_FIELDS)
    if from_credential and changed:
        _check_credential(db, request, can_use_vault)
    if from_variable and changed:
        names = _check_variables(db, request, can_use_variables, can_reveal_variables)
        values["secret_variable"] = names[normalize_name(request.secret_variable)]
        values["username_variable"] = names[normalize_name(user_variable)] if user_variable else None

    secret_encrypted = None
    if signs_in and not from_credential and not from_variable:
        if request.secret:
            try:
                secret_encrypted = criptografar(request.secret, associated_data=_SECRET_SCOPE)
            except Exception:
                logger.exception("E-mail: falha ao criptografar o segredo.")
                raise HTTPException(status_code=503, detail=_PROTECTION_UNAVAILABLE) from None
        elif row is None or not row.secret_encrypted:
            raise HTTPException(status_code=422, detail="Digite a senha ou o segredo.")
        elif any(getattr(row, name) != values[name] for name in _SECRET_TARGET_FIELDS):
            raise HTTPException(
                status_code=422, detail="Você mudou o servidor ou a conta. Digite a senha ou o segredo de novo."
            )
        else:
            secret_encrypted = row.secret_encrypted
    changed = changed or secret_encrypted != row.secret_encrypted

    if row is None:
        row = EmailSettings(id=1)
        db.add(row)
    for name, value in values.items():
        setattr(row, name, value)
    row.secret_encrypted = secret_encrypted
    row.code_minutes = request.code_minutes
    row.code_attempts = request.code_attempts
    row.resend_seconds = request.resend_seconds
    if changed:
        row.tested_at = None
    row.updated_at = datetime.utcnow()
    row.updated_by = actor.id
    db.commit()
    log_event(
        "Configuração de e-mail alterada" + (" (envio mudou: precisa testar)" if changed else ""),
        event="settings.email.updated", category="AUDIT", component=_COMPONENT, status="success",
        actor_user_id=actor.id, actor_username=actor.username, action="update",
        resource_type="email_settings", resource_id=1, resource_name=row.host,
    )
    return settings_view(db, include_credentials=can_use_vault, include_variables=can_use_variables)


def _credential_value(db: Session, credential_id: int, name: str) -> str:
    field = (
        db.query(VaultField)
        .filter(VaultField.credential_id == credential_id, VaultField.name == name)
        .order_by(VaultField.id)
        .first()
    )
    if field is None:
        raise HTTPException(status_code=409, detail="A credencial do e-mail não tem mais o campo escolhido.")
    if not field.is_secret:
        return (field.value or "").strip()
    return _decrypt(field.value or "", f"vault_field:{credential_id}").strip()


def _variable_value(db: Session, name: str) -> str:
    variable = variables_service.read_values(db, {normalize_name(name)}).get(normalize_name(name))
    if variable is None:
        raise HTTPException(status_code=409, detail="A variável do e-mail não existe mais. Escolha outra.")
    return variable.value.strip()


def _decrypt(value: str, scope: str) -> str:
    try:
        return descriptografar(value, associated_data=scope)
    except Exception as error:
        logger.error("E-mail: falha ao abrir o segredo guardado (%s).", type(error).__name__)
        raise HTTPException(status_code=503, detail=_PROTECTION_UNAVAILABLE) from None


def mail_server(db: Session) -> MailServer:
    """Servidor pronto para o envio, com o segredo lido agora."""

    row = get_settings(db)
    if row is None:
        raise HTTPException(status_code=409, detail=_NOT_CONFIGURED)
    username, secret = row.username, ""
    if row.auth_mode != "none":
        if row.vault_secret_field:
            if row.vault_credential_id is None:
                raise HTTPException(status_code=409, detail="A credencial do e-mail não existe mais. Escolha outra.")
            secret = _credential_value(db, row.vault_credential_id, row.vault_secret_field)
            if row.vault_username_field:
                username = _credential_value(db, row.vault_credential_id, row.vault_username_field)
        elif row.secret_variable:
            secret = _variable_value(db, row.secret_variable)
            if row.username_variable:
                username = _variable_value(db, row.username_variable)
        else:
            secret = _decrypt(row.secret_encrypted or "", _SECRET_SCOPE)
        if not username or not secret or any(ord(c) < 32 for c in username + secret):
            raise HTTPException(status_code=409, detail="O usuário ou a senha do e-mail está vazio ou tem quebra de linha.")
    return MailServer(
        host=row.host, port=row.port, security=row.security, auth_mode=row.auth_mode,
        from_name=row.from_name, from_address=row.from_address, username=username, secret=secret,
        oauth_token_url=row.oauth_token_url, oauth_client_id=row.oauth_client_id, oauth_scope=row.oauth_scope,
    )


def send_test(db: Session, actor: User, to: str) -> dict:
    server = mail_server(db)
    version = get_settings(db).updated_at
    actor_id, actor_name = actor.id, actor.username
    english = effective_locale(db, actor) == "en"
    db.commit()  # não segura a transação enquanto o servidor responde

    def record(status: str, message: str) -> None:
        log_event(
            message, event="settings.email.tested", category="AUDIT", component=_COMPONENT, status=status,
            actor_user_id=actor_id, actor_username=actor_name, action="test",
            resource_type="email_settings", resource_id=1, resource_name=server.host,
        )

    try:
        send_mail(
            server, to=to, subject="SAVANNAZ email test" if english else "Teste de e-mail do SAVANNAZ",
            text=(
                "This is a test. SAVANNAZ was able to send email with these settings.\n" if english
                else "Este é um teste. O SAVANNAZ conseguiu enviar e-mail com esta configuração.\n"
            ),
        )
    except MailError as error:
        record("failed", f"Teste de e-mail falhou (motivo: {error.kind}, código: {error.smtp_code or '-'})")
        raise HTTPException(status_code=502, detail=str(error)) from None
    tested_at = datetime.utcnow()
    # Só vale se ninguém mudou a configuração durante o teste.
    updated = (
        db.query(EmailSettings)
        .filter(EmailSettings.id == 1, EmailSettings.updated_at == version)
        .update({EmailSettings.tested_at: tested_at}, synchronize_session=False)
    )
    db.commit()
    if not updated:
        raise HTTPException(status_code=409, detail="A configuração mudou durante o teste. Teste de novo.")
    record("success", "Teste de e-mail enviado")
    return {"status": "success", "message": f"E-mail de teste enviado para {to}.", "tested_at": tested_at}
