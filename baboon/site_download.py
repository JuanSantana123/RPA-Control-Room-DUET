"""Download de uma página de site, só com a biblioteca padrão.

O mesmo arquivo roda no Lion e vai dentro do pacote "documentos" da
máquina de IA (baboon.document_remote): não pode importar nada do Lion.
O que deu errado volta como código; nunca leva o corpo da resposta.
"""

from __future__ import annotations

import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

USER_AGENT = "SAVANNAZ-Conhecimento/1.0"

MENSAGENS = {
    "esquema": "Endereço precisa começar com http:// ou https://.",
    "redirecionou_demais": "O site redirecionou vezes demais.",
    "redirecionou_para_fora": "O site redirecionou para um endereço que não é http ou https.",
    "grande": "A página passa do limite de {numero} MB.",
    "http": "O site respondeu com erro {numero}.",
    "conexao": "Não foi possível acessar o site.",
    "vazia": "O site devolveu uma página vazia.",
}


class SiteFalhou(ValueError):
    """Site que não pôde ser lido. A mensagem vai para a tela."""

    def __init__(self, codigo: str, numero: int | None = None):
        self.codigo, self.numero = codigo, numero
        super().__init__(MENSAGENS[codigo].format(numero=numero))


class _Redirecionamentos(urllib.request.HTTPRedirectHandler):
    """Conta os redirecionamentos e confere o endereço de cada um."""

    def __init__(self, maximo: int):
        super().__init__()
        self.maximo = maximo
        self.max_redirections = maximo
        self.contagem = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.contagem += 1
        if self.contagem > self.maximo:
            raise SiteFalhou("redirecionou_demais")
        if urlsplit(newurl).scheme.lower() not in ("http", "https"):
            raise SiteFalhou("redirecionou_para_fora")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def montar_abridor(max_redirects: int):
    return urllib.request.build_opener(_Redirecionamentos(max_redirects))


def baixar_site(url: str, *, max_bytes: int, timeout: float, max_redirects: int, abridor=None) -> tuple[bytes, str]:
    """Baixa a página. Devolve (conteúdo, endereço final). Lança SiteFalhou."""

    if urlsplit(url).scheme.lower() not in ("http", "https"):
        raise SiteFalhou("esquema")
    abridor = abridor or montar_abridor(max_redirects)
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    megas = max_bytes // (1024 * 1024)
    try:
        with abridor.open(pedido, timeout=timeout) as resposta:
            tamanho = resposta.headers.get("Content-Length") if resposta.headers else None
            if tamanho and tamanho.isdigit() and int(tamanho) > max_bytes:
                raise SiteFalhou("grande", megas)
            conteudo = resposta.read(max_bytes + 1)
            final = resposta.geturl() if hasattr(resposta, "geturl") else url
    except SiteFalhou:
        raise
    except urllib.error.HTTPError as erro:
        raise SiteFalhou("http", erro.code) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError, ValueError):
        raise SiteFalhou("conexao") from None
    if len(conteudo) > max_bytes:
        raise SiteFalhou("grande", megas)
    if not conteudo:
        raise SiteFalhou("vazia")
    return conteudo, final or url
