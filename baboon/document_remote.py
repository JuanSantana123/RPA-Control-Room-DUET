"""Leitura de DOCX, XLSX, TXT, CSV, MD, HTML e de sites na máquina de IA.

Um pacote interno leva para a máquina o mesmo código de leitura do Lion
(baboon/knowledge_extract.py e baboon/site_download.py), sem biblioteca
para instalar. O arquivo, ou o endereço do site, vai só no pedido.

A máquina devolve o texto com o lugar de cada pedaço (linha, parágrafo,
aba). Tudo é conferido aqui; cortar em trechos, guardar e buscar
continuam no Lion. Site que devolve PDF volta inteiro, para passar pelo
leitor de PDF escolhido em Configurações.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from baboon import knowledge_extract, pdf_remote, site_download

REFERENCIA = "documento"
PREFIXO = "Leitura de arquivo"

# Espera além do tempo do próprio site: abrir o Python e ler a página.
SITE_MARGEM_SECONDS = 60
SITE_TIMEOUT_MAXIMO_SECONDS = 1200

# O que a leitura pode dizer que deu errado. Outra coisa vinda da máquina
# não vai para a tela (um teste confere com knowledge_extract).
MENSAGENS_DE_LEITURA = (
    "Arquivo compactado suspeito (expande demais ao abrir).",
    "Arquivo grande demais depois de aberto.",
    "Documento com definições internas não aceitas.",
    "Documento corrompido.",
    "Conteúdo binário.",
)

_UNIDADES = ("linha", "página", "parágrafo", "parte")

FONTE_DOCUMENTOS = '''"""
Leitura de arquivos e de sites feita na máquina de IA pelo SAVANNAZ.

Pacote interno do Lion. A saída tem uma linha JSON e, quando o site
devolve um PDF, os bytes dele em seguida.
"""

import base64
import json

import knowledge_extract
import site_download


def _limpo(texto):
    return texto.encode("utf-8", "replace").decode("utf-8") if texto else texto


def _ler(tipo, conteudo):
    try:
        lido = knowledge_extract.extrair(tipo, conteudo)
    except knowledge_extract.ExtracaoFalhou as erro:
        return {"falha": "leitura", "mensagem": str(erro)}
    return {
        "tipo": tipo,
        "tamanho": len(conteudo),
        "titulo": _limpo(lido.titulo),
        "unidades": [[u.tipo, u.numero, _limpo(u.texto), _limpo(u.grupo)] for u in lido.unidades],
    }


def _site(url, limites):
    try:
        conteudo, final = site_download.baixar_site(url, **limites)
    except site_download.SiteFalhou as erro:
        return {"falha": "site", "codigo": erro.codigo, "numero": erro.numero}, b""
    try:
        tipo = knowledge_extract.detectar_tipo(final, conteudo)
    except knowledge_extract.TipoRecusado:
        return {"falha": "tipo"}, b""
    if tipo == "pdf":
        return {"tipo": tipo, "tamanho": len(conteudo)}, conteudo
    return _ler(tipo, conteudo), b""


def baixar(referencia, contexto):
    config, pedido = contexto["config"], contexto["credencial"]
    corpo = b""
    if "site" in config:
        cabecalho, corpo = _site(pedido["url"], config["site"])
    else:
        cabecalho = _ler(config["tipo"], base64.b64decode(pedido["documento"]))
    return "documento.json", json.dumps(cabecalho, ensure_ascii=False).encode("utf-8") + b"\\n" + corpo
'''


@dataclass
class SiteLido:
    tipo: str
    tamanho: int
    extraido: knowledge_extract.Extraido | None
    # Só quando o site devolveu um PDF: falta passar pelo leitor de PDF.
    pdf: bytes | None = None


def _codigo_do_lion(nome: str) -> str:
    # Sem \r: o SHA-256 do pacote não pode mudar com o fim de linha do Windows.
    return (Path(__file__).parent / nome).read_bytes().decode("utf-8").replace("\r\n", "\n")


@functools.lru_cache(maxsize=None)
def pacote() -> tuple[str, bytes]:
    """ZIP sempre igual para o mesmo código (SHA-256 estável)."""

    conteudo = pdf_remote.montar_zip((
        ("fonte.py", FONTE_DOCUMENTOS),
        ("knowledge_extract.py", _codigo_do_lion("knowledge_extract.py")),
        ("site_download.py", _codigo_do_lion("site_download.py")),
    ))
    return hashlib.sha256(conteudo).hexdigest(), conteudo


def _estranha() -> pdf_remote.LeitorIndisponivel:
    return pdf_remote.falhou("a máquina de IA devolveu uma resposta inválida.", PREFIXO)


def _texto(valor) -> str:
    if not isinstance(valor, str):
        raise _estranha()
    try:
        valor.encode("utf-8")
    except UnicodeEncodeError:
        raise _estranha() from None
    # Sem \x00: o PostgreSQL não grava.
    return valor.replace("\x00", "")


def _inteiro(valor) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < 2**31:
        raise _estranha()
    return valor


def _unidade(item) -> knowledge_extract.Unidade:
    if not isinstance(item, list) or len(item) != 4 or item[0] not in _UNIDADES:
        raise _estranha()
    return knowledge_extract.Unidade(item[0], _inteiro(item[1]), _texto(item[2]), _texto(item[3]))


def _levantar_falha(dados: dict) -> None:
    falha = dados["falha"]
    if falha == "leitura" and dados.get("mensagem") in MENSAGENS_DE_LEITURA:
        raise knowledge_extract.ExtracaoFalhou(dados["mensagem"])
    if falha == "tipo":
        raise knowledge_extract.TipoRecusado("Conteúdo não aceito.")
    codigo = dados.get("codigo")
    if falha == "site" and isinstance(codigo, str) and codigo in site_download.MENSAGENS:
        numero = dados.get("numero")
        raise site_download.SiteFalhou(codigo, None if numero is None else _inteiro(numero))
    raise _estranha()


def _ler_saida(saida: bytes) -> SiteLido:
    linha, _, corpo = saida.partition(b"\n")
    try:
        dados = json.loads(linha.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _estranha() from None
    if not isinstance(dados, dict):
        raise _estranha()
    if "falha" in dados:
        _levantar_falha(dados)
    tipo, tamanho = dados.get("tipo"), _inteiro(dados.get("tamanho"))
    if not isinstance(tipo, str) or tipo not in knowledge_extract.TIPOS:
        raise _estranha()
    if tipo == "pdf":
        if tamanho != len(corpo) or not corpo.startswith(b"%PDF-"):
            raise _estranha()
        return SiteLido(tipo, tamanho, None, corpo)
    titulo, unidades = dados.get("titulo"), dados.get("unidades")
    if not isinstance(unidades, list):
        raise _estranha()
    return SiteLido(tipo, tamanho, knowledge_extract.Extraido(
        None if titulo is None else _texto(titulo), [_unidade(item) for item in unidades],
    ))


def ler_arquivo(
    executor, tipo: str, conteudo: bytes, *, fila_segundos: float | None = None, relogio=None, dormir=None,
) -> knowledge_extract.Extraido:
    """Arquivo que não é PDF, lido na máquina de IA menos ocupada."""

    pdf_remote.conferir_tamanho(conteudo, "o arquivo", PREFIXO)
    lido = _ler_saida(pdf_remote.pedir(
        executor, pacote(), REFERENCIA, {"tipo": tipo},
        {"documento": base64.b64encode(conteudo).decode("ascii")},
        tamanho=len(conteudo), alvo="este arquivo", prefixo=PREFIXO,
        fila_segundos=fila_segundos, relogio=relogio, dormir=dormir,
    ))
    if lido.extraido is None or lido.tipo != tipo:
        raise _estranha()
    return lido.extraido


def ler_site(
    executor, url: str, *, max_bytes: int, timeout: float, max_redirects: int,
    fila_segundos: float | None = None, relogio=None, dormir=None,
) -> SiteLido:
    """Página baixada e lida na máquina de IA. Lança SiteFalhou como o Lion."""

    limites = {
        "max_bytes": min(max_bytes, pdf_remote.MAX_TEXTO_BYTES),
        "timeout": timeout,
        "max_redirects": max_redirects,
    }
    tempo = max(timeout * (max_redirects + 1) + SITE_MARGEM_SECONDS, pdf_remote.LEITURA_TIMEOUT_SECONDS)
    return _ler_saida(pdf_remote.pedir(
        # O endereço pode ter senha ou chave: vai junto do que é segredo.
        executor, pacote(), REFERENCIA, {"site": limites}, {"url": url},
        tamanho=0, alvo="o site", prefixo=PREFIXO,
        timeout=min(tempo, SITE_TIMEOUT_MAXIMO_SECONDS),
        fila_segundos=fila_segundos, relogio=relogio, dormir=dormir,
    ))
