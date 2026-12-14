from dataclasses import dataclass
from datetime import datetime

from auth.session_credentials import (
    MOTIVO_EXPIRADA,
    MOTIVO_INATIVIDADE,
    SESSAO_INATIVIDADE_MAXIMA,
    hash_credencial,
)
from database import SessionLocal
from models import User, UserSession


@dataclass(frozen=True)
class ResultadoSessao:
    """Resultado da validação de uma sessão do navegador.

    usuario:
        Usuário autenticado, ou None quando a sessão não vale.

    motivo:
        Por que a sessão não vale, quando o motivo é conhecido
        (ver auth.session_credentials). None quando a sessão vale
        ou quando o cookie não corresponde a nenhuma sessão.
    """

    usuario: User | None
    motivo: str | None = None


def _resolver_sessao(db, session_id: str | None, *, registrar_atividade: bool):
    if not session_id:
        return ResultadoSessao(usuario=None)

    # O banco guarda somente o hash do session_id.
    sessao = db.query(
        UserSession
    ).filter(
        UserSession.session_id == hash_credencial(session_id),
    ).first()

    if not sessao:
        return ResultadoSessao(usuario=None)

    # Uma sessão já revogada informa o motivo registrado na revogação
    # (logout, outro computador, inatividade ou expiração).
    if sessao.revoked:
        return ResultadoSessao(usuario=None, motivo=sessao.revoked_reason)

    agora = datetime.utcnow()

    # A sessão deixa de ser válida exatamente no instante
    # definido em expires_at, mesmo que a pessoa esteja usando o Lion.
    if sessao.expires_at <= agora:
        sessao.revoked = 1
        sessao.revoked_reason = MOTIVO_EXPIRADA
        db.commit()
        return ResultadoSessao(usuario=None, motivo=MOTIVO_EXPIRADA)

    # Sem uso por mais de SESSAO_INATIVIDADE_MAXIMA, a sessão termina.
    # Linhas antigas sem last_activity_at usam created_at.
    ultima_atividade = sessao.last_activity_at or sessao.created_at
    if ultima_atividade + SESSAO_INATIVIDADE_MAXIMA <= agora:
        sessao.revoked = 1
        sessao.revoked_reason = MOTIVO_INATIVIDADE
        db.commit()
        return ResultadoSessao(usuario=None, motivo=MOTIVO_INATIVIDADE)

    # Busca o usuário associado à sessão.
    #
    # Além de verificar o ID, exige que o usuário
    # esteja ativo para continuar autenticado.
    usuario = db.query(
        User
    ).filter(
        User.id == sessao.user_id,
        User.is_active == 1
    ).first()

    if usuario and registrar_atividade:
        sessao.last_activity_at = agora
        db.commit()
        # O commit expira os atributos; recarrega o usuário antes de
        # a sessão do banco ser fechada por quem chamou.
        db.refresh(usuario)

    return ResultadoSessao(usuario=usuario)


def resolver_sessao_navegador(session_id: str | None) -> ResultadoSessao:
    """
    Valida a sessão do navegador sem renová-la.

    Chamadas comuns de API, inclusive as atualizações automáticas
    das telas, passam por aqui e não contam como uso.
    """

    db = SessionLocal()

    try:
        return _resolver_sessao(db, session_id, registrar_atividade=False)

    finally:
        db.close()


def registrar_atividade_sessao(session_id: str | None) -> ResultadoSessao:
    """
    Valida a sessão do navegador e registra uma ação real da pessoa.

    Usada somente por POST /auth/activity.
    """

    db = SessionLocal()

    try:
        return _resolver_sessao(db, session_id, registrar_atividade=True)

    finally:
        db.close()


def obter_usuario_da_sessao(session_id: str | None):
    """
    Retorna o usuário associado à sessão.
    Retorna None caso a sessão seja inválida,
    expirada, inativa ou revogada.
    """

    return resolver_sessao_navegador(session_id).usuario
