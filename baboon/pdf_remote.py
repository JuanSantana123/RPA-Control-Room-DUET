"""Leitores locais de PDF rodando numa máquina de IA (Cheetah).

O Lion entrega o PDF a um Device de IA, que roda um pacote interno
(fonte.py + requirements.txt com a versão fixa do leitor escolhido),
isolado como as Fontes: conta sem privilégio, ambiente próprio e pasta
de trabalho apagada no fim.

- O PDF vai só no pedido, nunca dentro do pacote: não fica na máquina.
- O texto devolvido é conferido aqui antes de virar páginas.
- A primeira leitura numa máquina instala o leitor pelo índice de
  pacotes configurado no Cheetah.
- Sem máquina, a leitura falha com mensagem clara: o Lion não lê no
  lugar dela.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import io
import json
import random
import time
import zipfile

from sqlalchemy.orm import Session

from baboon import ai_remote, assistant_runs, knowledge_extract, source_remote, sources
from baboon.sources import SourceError

REFERENCIA = "pdf"

# O Cheetah 1.0.14 aceita 96 MB no corpo do /run; em base64 o PDF cresce 1/3.
MAX_PDF_BYTES = 64 * 1024 * 1024
MAX_TEXTO_BYTES = 50 * 1024 * 1024
CHEETAH_MINIMO = "1.0.14"
# Até o 1.0.13 o corpo do /run era limitado a 2 MB.
PDF_GRANDE_PARA_CHEETAH_ANTIGO = 1_400_000

LEITURA_TIMEOUT_SECONDS = 300
FILA_TIMEOUT_SECONDS = 300
ESPERA_BASE_SECONDS = 0.5
ESPERA_SORTEIO_SECONDS = 1.0

# Versões iguais às do Lion (runtime_requirements.lock, conferido em teste),
# com as dependências de cada leitor.
REQUISITOS = {
    "pypdf": ("pypdf==7.4.1",),
    "pdfminer": (
        "pdfminer.six==20260107",
        "cffi==2.1.1",
        "charset-normalizer==3.5.3",
        "cryptography==50.0.1",
        "pycparser==3.12",
    ),
    "pypdfium2": ("pypdfium2==5.15.2",),
}


class LeitorIndisponivel(knowledge_extract.ExtracaoFalhou):
    """O leitor escolhido falhou (serviço, rede ou máquina), não o arquivo."""


# Mesma leitura de baboon.knowledge_extract (_pdf_*); os testes comparam os dois.
FONTE_PDF = '''"""
Leitura de PDF feita na máquina de IA pelo SAVANNAZ.

Pacote interno do Lion. Recebe o PDF no pedido e devolve o texto de
cada página. Falha volta só com o tipo (senha, corrompido).
"""

import base64
import io
import json


class _ComSenha(Exception):
    pass


def _pypdf(conteudo):
    from pypdf import PdfReader

    leitor = PdfReader(io.BytesIO(conteudo))
    if leitor.is_encrypted:
        raise _ComSenha
    return [pagina.extract_text() or "" for pagina in leitor.pages]


def _pdfminer(conteudo):
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer
    from pdfminer.pdfdocument import PDFEncryptionError

    try:
        return [
            "".join(e.get_text() for e in pagina if isinstance(e, LTTextContainer))
            for pagina in extract_pages(io.BytesIO(conteudo))
        ]
    except PDFEncryptionError:
        raise _ComSenha from None


def _pypdfium2(conteudo):
    import pypdfium2 as pdfium

    try:
        documento = pdfium.PdfDocument(conteudo)
    except pdfium.PdfiumError as erro:
        if getattr(erro, "err_code", None) == 4:  # FPDF_ERR_PASSWORD
            raise _ComSenha from None
        raise
    textos = []
    try:
        for pagina in documento:
            try:
                camada = pagina.get_textpage()
                try:
                    textos.append(camada.get_text_bounded())
                finally:
                    camada.close()
            finally:
                pagina.close()
    finally:
        documento.close()
    return textos


_LEITORES = {"pypdf": _pypdf, "pdfminer": _pdfminer, "pypdfium2": _pypdfium2}


def baixar(referencia, contexto):
    ler = _LEITORES[contexto["config"]["leitor"]]
    conteudo = base64.b64decode(contexto["credencial"]["documento"])
    try:
        textos = ler(conteudo)
    except ImportError:
        raise
    except _ComSenha:
        resultado = {"falha": "senha"}
    except Exception:
        resultado = {"falha": "corrompido"}
    else:
        resultado = {"paginas": [t.encode("utf-8", "replace").decode("utf-8") for t in textos]}
    return "pdf.json", json.dumps(resultado, ensure_ascii=False).encode("utf-8")
'''


@functools.lru_cache(maxsize=None)
def pacote(leitor: str) -> tuple[str, bytes]:
    """ZIP sempre igual para cada leitor (SHA-256 estável)."""

    requisitos = "\n".join(REQUISITOS[leitor]) + "\n"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as arquivo:
        for nome, texto in (("fonte.py", FONTE_PDF), ("requirements.txt", requisitos)):
            info = zipfile.ZipInfo(nome, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            arquivo.writestr(info, texto.encode("utf-8"))
    conteudo = buffer.getvalue()
    return hashlib.sha256(conteudo).hexdigest(), conteudo


def criar_executor(db: Session):
    return source_remote.ExecutorRemoto(db, papel="leitor_pdf")


_ATUALIZE = f"Atualize o Cheetah da máquina de IA para a versão {CHEETAH_MINIMO} ou mais nova."


def _mensagem(codigo: str, tamanho: int) -> str:
    if codigo == "sem_maquina_ia":
        return (
            "Nenhuma máquina de IA disponível. Em Devices, confira se há um Device online "
            "com Função IA ou RPA e IA."
        )
    if codigo == "pedido_grande":
        return f"este PDF não cabe na versão do Cheetah instalada. {_ATUALIZE}"
    if codigo == "device_indisponivel" and tamanho > PDF_GRANDE_PARA_CHEETAH_ANTIGO:
        # Um Cheetah antigo pode fechar a conexão antes de responder "grande".
        return f"a máquina de IA não respondeu. Confira se está ligada. {_ATUALIZE}"
    if codigo == "tempo_esgotado":
        return "a máquina de IA passou do tempo para ler este PDF."
    if codigo in ("ambiente_falhou", "ambiente_pendente", "instalacao_em_andamento"):
        return (
            "a máquina de IA não conseguiu instalar o leitor, ou a instalação ainda está em andamento. "
            "Confira se ela alcança o endereço de pacotes e tente de novo."
        )
    if codigo in source_remote.CODIGOS_DA_CONTA:
        return f"a conta de execução da máquina de IA foi recusada pelo Windows ({codigo})."
    return f"a máquina de IA não conseguiu ler o PDF (código {codigo})."


def _falhou(mensagem: str) -> LeitorIndisponivel:
    return LeitorIndisponivel(f"Leitor de PDF: {mensagem}")


def _ler_saida(saida: bytes) -> knowledge_extract.Extraido:
    estranha = _falhou("a máquina de IA devolveu uma resposta inválida.")
    try:
        dados = json.loads(saida.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise estranha from None
    if not isinstance(dados, dict):
        raise estranha
    if dados.get("falha") == "senha":
        raise knowledge_extract.ExtracaoFalhou(knowledge_extract._PDF_COM_SENHA)
    if dados.get("falha") == "corrompido":
        raise knowledge_extract.ExtracaoFalhou(knowledge_extract._PDF_CORROMPIDO)
    paginas = dados.get("paginas")
    if not isinstance(paginas, list) or not all(isinstance(texto, str) for texto in paginas):
        raise estranha
    try:
        "".join(paginas).encode("utf-8")
    except UnicodeEncodeError:
        raise estranha from None
    return knowledge_extract._paginas(paginas)


def ler_pdf(
    executor,
    leitor: str,
    conteudo: bytes,
    *,
    relogio=time.monotonic,
    dormir=time.sleep,
) -> knowledge_extract.Extraido:
    """Texto do PDF por página, lido na máquina de IA menos ocupada."""

    if len(conteudo) > MAX_PDF_BYTES:
        raise _falhou(
            f"o PDF é grande demais para a máquina de IA (máximo {MAX_PDF_BYTES // (1024 * 1024)} MB). "
            "Use um PDF menor ou mude a leitura para o Lion em Configurações."
        )
    sha256 = ai_remote.garantir_pacote(pacote(leitor))
    credencial = {"documento": base64.b64encode(conteudo).decode("ascii")}
    prazo_final = relogio() + FILA_TIMEOUT_SECONDS
    while True:
        assistant_runs.verificar_cancelamento(getattr(executor, "db", None))
        if not executor.todos_cheios():
            try:
                _, saida = sources.baixar(
                    sha256, REFERENCIA, {"leitor": leitor}, credencial,
                    timeout=LEITURA_TIMEOUT_SECONDS, limite_bytes=MAX_TEXTO_BYTES, executor=executor,
                )
                return _ler_saida(saida)
            except SourceError as erro:
                if erro.code != "device_ocupado":
                    raise _falhou(_mensagem(erro.code, len(conteudo))) from None
        if relogio() >= prazo_final:
            raise _falhou("as máquinas de IA estão ocupadas. Tente de novo em instantes.")
        dormir(ESPERA_BASE_SECONDS + random.random() * ESPERA_SORTEIO_SECONDS)
