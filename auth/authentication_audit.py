# ============================================================
# AUDITORIA - AUTENTICAÇÃO
# ============================================================
#
# Responsabilidade:
#     Centralizar os eventos estruturados relacionados
#     à segurança do processo de autenticação.
#
# Este módulo NÃO:
#     - valida senha;
#     - cria sessão;
#     - controla rate limit;
#     - autentica usuário.
#
# Senhas, hashes, tokens e session_id nunca são registrados.
# ============================================================

import logging

from core.event_logger import log_event


# ============================================================
# LOGIN RECUSADO
# ============================================================

def registrar_login_falho(
    *,
    username: str,
    user_id: int | None = None,
) -> None:
    """
    Registra uma tentativa de login que falhou na autenticação.

    O mesmo evento é utilizado tanto para username inexistente
    quanto para senha incorreta, evitando expor detalhes
    desnecessários sobre a credencial.
    """

    log_event(
        "Falha de autenticação no login",
        event="auth.login.failed",
        category="SECURITY",
        component="auth",
        status="failed",

        action="login",

        resource_type="user",
        resource_id=user_id,
        resource_name=username,

        ui_visible=True,
        level=logging.WARNING,
    )


# ============================================================
# CONTA INATIVA
# ============================================================

def registrar_login_conta_inativa(
    *,
    user_id: int,
    username: str,
) -> None:
    """
    Registra tentativa de login utilizando uma conta inativa.

    O usuário ainda não está autenticado, portanto ele não é
    registrado como actor do evento.
    """

    log_event(
        "Login bloqueado para conta inativa",
        event="auth.account.inactive",
        category="SECURITY",
        component="auth",
        status="failed",

        action="login",

        resource_type="user",
        resource_id=user_id,
        resource_name=username,

        ui_visible=True,
        level=logging.WARNING,
    )

# ============================================================
# FLUXO DE ACESSO (SENHA, MFA, SESSÃO)
# ============================================================
#
# Os eventos abaixo descrevem cada etapa do acesso para que um
# operador consiga reconstruir, pela página de logs, por que um
# usuário entrou, foi recusado ou bloqueado.
#
# Nunca recebem código TOTP, código de recuperação, segredo do
# autenticador, token de desafio, session_id ou senha.
# ============================================================

def _registrar_evento_acesso(
    mensagem: str,
    *,
    event: str,
    status: str,
    action: str,
    user_id: int | None,
    username: str | None,
    autenticado: bool = False,
    level: int = logging.INFO,
) -> None:
    log_event(
        mensagem,
        event=event,
        category="SECURITY",
        component="auth",
        status=status,
        action=action,
        actor_user_id=user_id if autenticado else None,
        actor_username=username if autenticado else None,
        resource_type="user",
        resource_id=user_id,
        resource_name=username,
        ui_visible=True,
        level=level,
    )


def registrar_login_bloqueado(*, username: str, retry_after: int) -> None:
    """Login recusado porque o limite de tentativas está ativo."""

    _registrar_evento_acesso(
        f"Login bloqueado temporariamente por excesso de tentativas "
        f"(liberação em {int(retry_after)} s)",
        event="auth.login.rate_limited",
        status="blocked",
        action="login",
        user_id=None,
        username=username,
        level=logging.WARNING,
    )


def registrar_senha_validada(*, user_id: int, username: str, proxima_etapa: str) -> None:
    """Senha correta; o acesso segue para a etapa indicada."""

    etapas = {
        "password_change": "troca da senha temporária",
        "mfa_enrollment": "configuração do autenticador",
        "mfa_verify": "código do autenticador",
        "email_code": "código enviado por e-mail",
    }
    _registrar_evento_acesso(
        f"Senha validada; acesso aguardando {etapas.get(proxima_etapa, proxima_etapa)}",
        event="auth.login.password_accepted",
        status="pending",
        action="login",
        user_id=user_id,
        username=username,
    )


def registrar_sessao_criada(*, user_id: int, username: str) -> None:
    """Acesso concluído: uma sessão do navegador foi emitida."""

    _registrar_evento_acesso(
        "Login concluído; sessão iniciada",
        event="auth.login.succeeded",
        status="success",
        action="login",
        user_id=user_id,
        username=username,
        autenticado=True,
    )


def registrar_senha_inicial_trocada(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Senha temporária substituída no primeiro acesso; sessões anteriores revogadas",
        event="auth.password.initial_changed",
        status="success",
        action="change_password",
        user_id=user_id,
        username=username,
        autenticado=True,
    )


def registrar_mfa_configuracao_iniciada(*, user_id: int, username: str, novo_segredo: bool) -> None:
    _registrar_evento_acesso(
        "Configuração do autenticador iniciada"
        + ("" if novo_segredo else " (reaproveitando o QR Code deste desafio)"),
        event="auth.mfa.enrollment_started",
        status="pending",
        action="mfa_enroll",
        user_id=user_id,
        username=username,
    )


def registrar_mfa_configurado(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Autenticador confirmado e códigos de recuperação gerados",
        event="auth.mfa.enrolled",
        status="success",
        action="mfa_enroll",
        user_id=user_id,
        username=username,
        autenticado=True,
    )


def registrar_codigo_mfa_recusado(
    *,
    user_id: int,
    username: str,
    tentativa: int,
    maximo: int,
    etapa: str,
) -> None:
    """Código do autenticador recusado; informa o contador do desafio."""

    acao = {"mfa_enrollment": "mfa_enroll", "email_code": "email_code_verify"}.get(etapa, "mfa_verify")
    origem = "enviado por e-mail" if etapa == "email_code" else "do autenticador"
    esgotado = tentativa >= maximo
    _registrar_evento_acesso(
        f"Código {origem} recusado (tentativa {tentativa} de {maximo})"
        + ("; desafio encerrado, é necessário entrar novamente" if esgotado else ""),
        event="auth.mfa.challenge_exhausted" if esgotado else "auth.mfa.code_rejected",
        status="blocked" if esgotado else "failed",
        action=acao,
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )


def registrar_codigo_email_enviado(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Código de acesso enviado por e-mail",
        event="auth.email_code.sent",
        status="success",
        action="email_code_send",
        user_id=user_id,
        username=username,
    )


def registrar_codigo_email_nao_enviado(*, user_id: int, username: str, motivo: str) -> None:
    """``motivo`` é um nome controlado, nunca a resposta do servidor."""

    _registrar_evento_acesso(
        f"Código de acesso não enviado por e-mail (motivo: {motivo})",
        event="auth.email_code.send_failed",
        status="failed",
        action="email_code_send",
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )


def registrar_senha_inicial_vencida(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Acesso recusado: a senha inicial venceu",
        event="auth.initial_password.expired",
        status="failed",
        action="login",
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )


def registrar_codigo_recuperacao_usado(*, user_id: int, username: str, restantes: int) -> None:
    _registrar_evento_acesso(
        f"Código de recuperação utilizado no lugar do autenticador "
        f"({int(restantes)} restantes)",
        event="auth.mfa.recovery_code_used",
        status="success",
        action="mfa_verify",
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )


def registrar_mfa_indisponivel(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Acesso interrompido: o autenticador do usuário precisa ser configurado novamente",
        event="auth.mfa.unavailable",
        status="failed",
        action="mfa_verify",
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )


def registrar_desafio_recusado(*, motivo: str) -> None:
    """
    Desafio de pré-autenticação inválido, expirado ou fora de etapa.

    O usuário não é conhecido com segurança neste ponto; apenas o
    motivo genérico (mesmo texto exibido ao cliente) é registrado.
    """

    log_event(
        f"Etapa de acesso recusada: {motivo}",
        event="auth.challenge.rejected",
        category="SECURITY",
        component="auth",
        status="failed",
        action="login",
        ui_visible=True,
        level=logging.WARNING,
    )


def registrar_logout(*, user_id: int, username: str, sessoes_revogadas: int) -> None:
    _registrar_evento_acesso(
        f"Logout realizado ({int(sessoes_revogadas)} credencial(is) revogada(s))",
        event="auth.logout",
        status="success",
        action="logout",
        user_id=user_id,
        username=username,
        autenticado=True,
    )


def registrar_token_api_emitido(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Token de API emitido (tokens anteriores do usuário revogados)",
        event="auth.api_token.issued",
        status="success",
        action="api_token",
        user_id=user_id,
        username=username,
        autenticado=True,
    )


def registrar_token_api_negado(*, user_id: int, username: str) -> None:
    _registrar_evento_acesso(
        "Token de API negado: usuário sem a permissão API:access",
        event="auth.api_token.denied",
        status="denied",
        action="api_token",
        user_id=user_id,
        username=username,
        level=logging.WARNING,
    )
