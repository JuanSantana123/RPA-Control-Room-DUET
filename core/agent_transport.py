"""Transporte único Control Room (Lion) -> Device (Cheetah).

Toda chamada ao Cheetah passa por aqui: HTTPS obrigatório e certificado do
Device fixado pela impressão digital recebida no vínculo do instalador.
Não existe fallback para HTTP; um Device sem certificado registrado é tratado
como inalcançável até ser reinstalado com um instalador atual.
"""

from __future__ import annotations

import ipaddress

import requests

from core.tls_pinning import TlsPinningError, normalizar_fingerprint, requisicao_fixada


class AgentTlsNotConfiguredError(requests.exceptions.ConnectionError):
    """O Device não possui certificado registrado para o canal protegido."""


MENSAGEM_DEVICE_SEM_CERTIFICADO = (
    "O Device não possui certificado de comunicação segura registrado. "
    "Gere um novo instalador na página Devices e reinstale o Cheetah."
)


def agent_url(host: object, port: object, path: str = "") -> str:
    """URL HTTPS do Cheetah; IPv6 literal recebe colchetes."""
    host_texto = str(host).strip()
    try:
        if ipaddress.ip_address(host_texto).version == 6:
            host_texto = f"[{host_texto}]"
    except ValueError:
        pass
    return f"https://{host_texto}:{int(port)}{path}"


def agent_request(method: str, url: str, *, fingerprint: str | None, **kwargs) -> requests.Response:
    """Executa uma chamada ao Cheetah aceitando somente o certificado fixado."""
    if not fingerprint:
        raise AgentTlsNotConfiguredError(MENSAGEM_DEVICE_SEM_CERTIFICADO)
    try:
        fixado = normalizar_fingerprint(fingerprint)
    except TlsPinningError as error:
        raise AgentTlsNotConfiguredError(MENSAGEM_DEVICE_SEM_CERTIFICADO) from error
    # O destino já foi validado; redirect levaria a conversa para outro host.
    kwargs.setdefault("allow_redirects", False)
    return requisicao_fixada(method, url, fixado, **kwargs)


def agent_get(url: str, *, fingerprint: str | None, **kwargs) -> requests.Response:
    return agent_request("GET", url, fingerprint=fingerprint, **kwargs)


def agent_post(url: str, *, fingerprint: str | None, **kwargs) -> requests.Response:
    return agent_request("POST", url, fingerprint=fingerprint, **kwargs)


def agent_put(url: str, *, fingerprint: str | None, **kwargs) -> requests.Response:
    return agent_request("PUT", url, fingerprint=fingerprint, **kwargs)
