"""
Texto do erro de uma Fonte, buscado na máquina que a rodou.

Exceção limitada à regra de não mostrar resposta de fora: só quem gerencia
os agentes pede, por uma etapa que já falhou. O corpo tem tamanho limitado,
é conferido campo a campo, passa pelo filtro de segredos e vai para a tela
como texto. O Lion não guarda nem registra o conteúdo.
"""

import json
import time

import requests
from pydantic import BaseModel, Field, ValidationError

from agents.token_security import AgentTokenSecurityError, descriptografar_agent_token
from baboon.source_remote import CODIGOS_DA_CONTA, CODIGOS_DE_MAQUINA, CONNECT_TIMEOUT_SECONDS
from core.agent_transport import AgentTlsNotConfiguredError, agent_get, agent_url
from core.log_sanitizer import sanitize_log_value
from core.tls_pinning import TlsPinningError
from models import Agent, BaboonAssistantRunStep


READ_TIMEOUT_SECONDS = 15
# Soma da leitura: uma máquina que responde aos poucos não prende a tela.
TOTAL_SECONDS = 30
MAX_BYTES = 1024 * 1024
MAX_ITENS = 10
CHEETAH_MINIMO = "1.0.14"


class FalhaAoBuscar(Exception):
    """code: cheetah_antigo, indisponivel ou resposta_invalida."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class _Diagnostico(BaseModel):
    quando: str | None = Field(default=None, max_length=64)
    operacao: str | None = Field(default=None, max_length=64)
    resultado: str | None = Field(default=None, max_length=64)
    texto: str


class _Resposta(BaseModel):
    diagnosticos: list[_Diagnostico] = Field(max_length=MAX_ITENS)


def tem_detalhe(etapa: BaboonAssistantRunStep) -> bool:
    """O código da Fonte rodou numa máquina e falhou.

    Falha da própria máquina ou da conta não chega ao código da Fonte.
    """

    return bool(
        etapa.status == "falhou"
        and etapa.request_id
        and etapa.agent_id
        and etapa.error_code not in CODIGOS_DE_MAQUINA
        and etapa.error_code not in CODIGOS_DA_CONTA
    )


def _ler_corpo(resposta: requests.Response, prazo: float) -> bytes:
    partes, total = [], 0
    for parte in resposta.iter_content(64 * 1024):
        total += len(parte)
        if total > MAX_BYTES or time.monotonic() > prazo:
            raise FalhaAoBuscar("resposta_invalida")
        partes.append(parte)
    return b"".join(partes)


def buscar(agent: Agent, request_id: str) -> list[dict]:
    """Erros guardados na máquina para o pedido, do mais novo ao mais antigo."""

    prazo = time.monotonic() + TOTAL_SECONDS
    try:
        token = descriptografar_agent_token(agent.agent_token_encrypted)
        resposta = agent_get(
            agent_url(agent.host, agent.port, f"/sources/diagnostics/{request_id}"),
            fingerprint=agent.tls_cert_sha256,
            headers={"Authorization": f"Bearer {token}"},
            timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
            allow_redirects=False,
            stream=True,
        )
    except (
        AgentTokenSecurityError, AgentTlsNotConfiguredError, TlsPinningError,
        requests.exceptions.RequestException, TypeError, ValueError,
    ):
        raise FalhaAoBuscar("indisponivel") from None
    try:
        if resposta.status_code == 404:
            raise FalhaAoBuscar("cheetah_antigo")
        if resposta.status_code != 200:
            raise FalhaAoBuscar("indisponivel")
        corpo = _Resposta.model_validate(json.loads(_ler_corpo(resposta, prazo)))
    except requests.exceptions.RequestException:
        raise FalhaAoBuscar("indisponivel") from None
    except (ValidationError, ValueError, RecursionError):
        raise FalhaAoBuscar("resposta_invalida") from None
    finally:
        resposta.close()
    return [
        {
            "when": sanitize_log_value(item.quando),
            "operation": sanitize_log_value(item.operacao),
            "result": sanitize_log_value(item.resultado),
            "text": sanitize_log_value(item.texto),
        }
        for item in corpo.diagnosticos
    ]
