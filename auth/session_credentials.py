"""Regras compartilhadas das credenciais de sessão do Lion.

O banco guarda somente o SHA-256 do ``session_id`` do navegador e do
``access_token`` da API. O valor original existe apenas no cookie ou no
cliente que o recebeu; quem lê o banco ou um backup não consegue entrar.

O ``session_id`` e o ``access_token`` são gerados por
``secrets.token_urlsafe``, com 256 bits ou mais de entropia. Por isso
um SHA-256 simples é suficiente: não há senha fraca para adivinhar.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta


# Uma sessão do navegador expira depois deste tempo sem uso. Só ações
# reais da pessoa contam como uso (POST /auth/activity); as
# atualizações automáticas das telas não renovam a sessão.
SESSAO_INATIVIDADE_MAXIMA = timedelta(minutes=30)

# Motivos persistidos em user_sessions.revoked_reason. Também são
# enviados ao navegador no header SESSAO_ENCERRADA_HEADER para que a
# tela de login explique por que a pessoa precisa entrar de novo.
MOTIVO_LOGOUT = "logout"
MOTIVO_SUBSTITUIDA = "replaced"
MOTIVO_INATIVIDADE = "idle"
MOTIVO_EXPIRADA = "expired"

SESSAO_ENCERRADA_HEADER = "X-Savannaz-Session-Ended"

# Mensagens PT-BR devolvidas no 401 quando o motivo é conhecido.
MENSAGENS_SESSAO_ENCERRADA = {
    MOTIVO_SUBSTITUIDA: (
        "Sua sessão foi encerrada porque você entrou em outro computador."
    ),
    MOTIVO_INATIVIDADE: "Sua sessão expirou por inatividade.",
    MOTIVO_EXPIRADA: "Sua sessão expirou. Entre novamente.",
}


def hash_credencial(valor: str) -> str:
    """Devolve o SHA-256 em hexadecimal minúsculo de uma credencial.

    A migração d5a9e3c7f1b2 usa exatamente este formato para converter
    as sessões que já existiam.
    """

    return hashlib.sha256(valor.encode("utf-8")).hexdigest()
