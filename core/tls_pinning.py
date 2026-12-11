"""Canal HTTPS com certificado fixado (pinning) entre Lion e Cheetah.

Lion e Cheetah usam certificados autoassinados gerados pelos instaladores.
Nenhuma autoridade certificadora pública participa da conversa: a confiança
vem exclusivamente da impressão digital SHA-256 do certificado, registrada
no vínculo do Device.

O adaptador desliga a validação por cadeia/hostname e exige, em troca, que o
certificado apresentado tenha exatamente a impressão digital esperada. Isso é
mais restrito que a validação comum: um certificado público válido, emitido
para qualquer nome, é recusado se não for o certificado fixado.
"""

from __future__ import annotations

import hashlib
import os
import re
import ssl
import warnings
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import InsecureRequestWarning


_FINGERPRINT_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class TlsPinningError(ValueError):
    """Impressão digital ausente ou malformada."""


def normalizar_fingerprint(valor: str | None) -> str:
    """Normaliza uma impressão digital SHA-256 para 64 hexadecimais minúsculos."""
    normalizado = re.sub(r"[\s:]", "", str(valor or "")).lower()
    if not _FINGERPRINT_PATTERN.fullmatch(normalizado):
        raise TlsPinningError("Impressão digital SHA-256 do certificado inválida.")
    return normalizado


def fingerprint_do_certificado_pem(pem: str) -> str:
    """Calcula a impressão digital SHA-256 do primeiro certificado PEM."""
    inicio = pem.find("-----BEGIN CERTIFICATE-----")
    fim_marcador = "-----END CERTIFICATE-----"
    fim = pem.find(fim_marcador, inicio)
    if inicio < 0 or fim < 0:
        raise TlsPinningError("Certificado PEM ausente.")
    der = ssl.PEM_cert_to_DER_cert(pem[inicio:fim + len(fim_marcador)])
    return hashlib.sha256(der).hexdigest()


class PinnedCertificateAdapter(HTTPAdapter):
    """Adapter requests que aceita somente o certificado fixado."""

    def __init__(self, fingerprint: str, **kwargs):
        self._fingerprint = normalizar_fingerprint(fingerprint)
        super().__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        pool_kwargs["assert_fingerprint"] = self._fingerprint
        pool_kwargs["cert_reqs"] = ssl.CERT_NONE
        pool_kwargs["assert_hostname"] = False
        super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        # verify=True faria o requests carregar o bundle certifi e exigir
        # cadeia pública. A verificação efetiva é a impressão digital
        # configurada no pool, que continua obrigatória.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", InsecureRequestWarning)
            return super().send(
                request,
                stream=stream,
                timeout=timeout,
                verify=False,
                cert=cert,
                proxies={},
            )


def sessao_fixada(fingerprint: str) -> requests.Session:
    """Sessão que só conversa por HTTPS com o certificado informado."""
    sessao = requests.Session()
    sessao.trust_env = False
    adapter = PinnedCertificateAdapter(fingerprint)
    sessao.adapters.clear()
    sessao.mount("https://", adapter)
    return sessao


def requisicao_fixada(method: str, url: str, fingerprint: str, **kwargs) -> requests.Response:
    """Executa uma única requisição HTTPS fixada e fecha a sessão."""
    if not str(url).lower().startswith("https://"):
        raise TlsPinningError("A comunicação protegida exige HTTPS.")
    with sessao_fixada(fingerprint) as sessao:
        return sessao.request(method, url, **kwargs)


# ============================================================
# CERTIFICADO DO PRÓPRIO LION
# ============================================================

_cache_certificado: tuple[str, float, str] | None = None


def caminho_certificado_lion() -> Path | None:
    valor = os.getenv("SAVANNAZ_TLS_CERT_FILE", "").strip()
    return Path(valor) if valor else None


def fingerprint_certificado_lion() -> str | None:
    """Impressão digital do certificado servido pelo Lion, se configurado."""
    global _cache_certificado
    caminho = caminho_certificado_lion()
    if caminho is None:
        return None
    try:
        mtime = caminho.stat().st_mtime
        if _cache_certificado and _cache_certificado[0] == str(caminho) and _cache_certificado[1] == mtime:
            return _cache_certificado[2]
        fingerprint = fingerprint_do_certificado_pem(caminho.read_text(encoding="ascii"))
    except (OSError, UnicodeError, ValueError):
        return None
    _cache_certificado = (str(caminho), mtime, fingerprint)
    return fingerprint


def certificado_lion_pem() -> str | None:
    """Conteúdo público (somente o certificado) servido pelo Lion."""
    caminho = caminho_certificado_lion()
    if caminho is None:
        return None
    try:
        texto = caminho.read_text(encoding="ascii")
    except (OSError, UnicodeError):
        return None
    inicio = texto.find("-----BEGIN CERTIFICATE-----")
    fim_marcador = "-----END CERTIFICATE-----"
    fim = texto.find(fim_marcador, inicio)
    if inicio < 0 or fim < 0:
        return None
    return texto[inicio:fim + len(fim_marcador)] + "\n"
