"""Leitura dos documentos das bases de conhecimento e dos anexos do chat.

O tipo vem do conteúdo, nunca só da extensão:

    %PDF-            -> pdf
    ZIP com word/    -> docx
    ZIP com xl/      -> xlsx
    texto            -> html, csv, md ou txt

Qualquer outra coisa (executável, imagem, ZIP comum) é recusada. O
texto lido é dado: vai para a IA como trecho, nunca como instrução.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from xml.etree import ElementTree

TIPOS = ("pdf", "docx", "xlsx", "txt", "csv", "md", "html")

_AMOSTRA = 8192


class TipoRecusado(ValueError):
    """Conteúdo que não é um documento aceito."""


def _texto_decodificado(conteudo: bytes) -> str | None:
    if conteudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return conteudo.decode("utf-16")
        except UnicodeDecodeError:
            return None
    amostra = conteudo[:_AMOSTRA]
    if b"\x00" in amostra:
        return None
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            texto = conteudo.decode(codificacao)
        except UnicodeDecodeError:
            continue
        # Controle além de tab/quebra de linha = binário.
        estranhos = sum(1 for c in texto[:_AMOSTRA] if ord(c) < 32 and c not in "\t\r\n\f")
        if estranhos > len(texto[:_AMOSTRA]) // 100 + 1:
            return None
        return texto
    return None


def _tipo_do_zip(conteudo: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            nomes = set(arquivo.namelist())
    except (zipfile.BadZipFile, OSError, ValueError) as erro:
        raise TipoRecusado("ZIP inválido.") from erro
    if "word/document.xml" in nomes:
        return "docx"
    if "xl/workbook.xml" in nomes:
        return "xlsx"
    raise TipoRecusado("ZIP que não é DOCX nem XLSX.")


def detectar_tipo(nome: str, conteudo: bytes) -> str:
    """Tipo aceito do conteúdo. Lança TipoRecusado."""

    if conteudo.startswith(b"%PDF-"):
        return "pdf"
    if conteudo.startswith(b"PK\x03\x04"):
        return _tipo_do_zip(conteudo)
    texto = _texto_decodificado(conteudo)
    if texto is None:
        raise TipoRecusado("Conteúdo binário.")
    inicio = texto[:1024].lstrip().lower()
    if inicio.startswith(("<!doctype html", "<html")) or "<html" in inicio[:300]:
        return "html"
    extensao = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if extensao in ("csv", "md"):
        return extensao
    if extensao in ("htm", "html"):
        return "html"
    return "txt"


# ------------------------------------------------------------
# Extração: o documento vira "unidades" com lugar (linha, página,
# parágrafo, parte, aba) e depois trechos para a busca.
# ------------------------------------------------------------

# Limites contra arquivo compactado que "explode" ao abrir.
_ZIP_MAX_DESCOMPACTADO = 200 * 1024 * 1024
_ZIP_MAX_TAXA = 200

_ROTULOS = {
    "linha": "linhas",
    "página": "páginas",
    "parágrafo": "parágrafos",
    "parte": "partes",
}


class ExtracaoFalhou(ValueError):
    """Documento que não pôde ser lido. A mensagem vai para a tela."""


@dataclass
class Unidade:
    tipo: str
    numero: int
    texto: str
    grupo: str = ""


@dataclass
class Extraido:
    titulo: str | None
    unidades: list[Unidade] = field(default_factory=list)


@dataclass
class Trecho:
    location: str
    text: str


def normalizar_busca(texto: str) -> str:
    """Minúsculas, sem acento e com espaços únicos: o texto da busca."""

    decomposto = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def _linhas(texto: str, tipo: str = "linha") -> list[Unidade]:
    unidades = []
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if linha.strip():
            unidades.append(Unidade(tipo, numero, linha.rstrip()))
    return unidades


class _LeitorHtml(HTMLParser):
    _IGNORAR = {"script", "style", "noscript", "template", "svg", "head"}
    _BLOCOS = {
        "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
        "section", "article", "header", "footer", "table", "ul", "ol", "pre", "blockquote",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.titulo_partes: list[str] = []
        self._ignorando = 0
        self._no_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._no_titulo = True
        elif tag in self._IGNORAR:
            self._ignorando += 1
        elif tag in self._BLOCOS:
            self.partes.append("\n")
        elif tag in ("td", "th"):
            self.partes.append(" | ")

    def handle_endtag(self, tag):
        if tag == "title":
            self._no_titulo = False
        elif tag in self._IGNORAR and self._ignorando:
            self._ignorando -= 1
        elif tag in self._BLOCOS:
            self.partes.append("\n")

    def handle_data(self, data):
        if self._no_titulo:
            self.titulo_partes.append(data)
        elif not self._ignorando:
            self.partes.append(data)


def _html(texto: str) -> Extraido:
    leitor = _LeitorHtml()
    leitor.feed(texto)
    leitor.close()
    corpo = "".join(leitor.partes)
    linhas = [" ".join(linha.split()) for linha in corpo.splitlines()]
    titulo = " ".join("".join(leitor.titulo_partes).split()) or None
    unidades = [Unidade("parte", n, linha) for n, linha in enumerate((l for l in linhas if l), start=1)]
    return Extraido(titulo[:255] if titulo else None, unidades)


def _ler_do_zip(arquivo: zipfile.ZipFile, nome: str, lidos: list[int]) -> bytes:
    info = arquivo.getinfo(nome)
    if info.compress_size and info.file_size / max(info.compress_size, 1) > _ZIP_MAX_TAXA:
        raise ExtracaoFalhou("Arquivo compactado suspeito (expande demais ao abrir).")
    lidos[0] += info.file_size
    if lidos[0] > _ZIP_MAX_DESCOMPACTADO:
        raise ExtracaoFalhou("Arquivo grande demais depois de aberto.")
    dados = arquivo.read(nome)
    if b"<!DOCTYPE" in dados[:4096] or b"<!ENTITY" in dados[:4096]:
        raise ExtracaoFalhou("Documento com definições internas não aceitas.")
    return dados


def _xml(dados: bytes) -> ElementTree.Element:
    try:
        return ElementTree.fromstring(dados)
    except ElementTree.ParseError as erro:
        raise ExtracaoFalhou("Documento corrompido.") from erro


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _docx(conteudo: bytes) -> Extraido:
    lidos = [0]
    with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
        raiz = _xml(_ler_do_zip(arquivo, "word/document.xml", lidos))
    unidades = []
    numero = 0
    for elemento in raiz.iter():
        if _local(elemento.tag) != "p":
            continue
        partes = []
        for filho in elemento.iter():
            nome = _local(filho.tag)
            if nome == "t" and filho.text:
                partes.append(filho.text)
            elif nome == "tab":
                partes.append("\t")
            elif nome in ("br", "cr"):
                partes.append("\n")
        texto = "".join(partes).strip()
        if texto:
            numero += 1
            unidades.append(Unidade("parágrafo", numero, texto))
    return Extraido(None, unidades)


_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _coluna(referencia: str) -> int:
    letras = re.match(r"[A-Z]+", referencia or "")
    if not letras:
        return 0
    total = 0
    for letra in letras.group(0):
        total = total * 26 + (ord(letra) - 64)
    return total - 1


def _xlsx(conteudo: bytes) -> Extraido:
    lidos = [0]
    unidades: list[Unidade] = []
    with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
        nomes = set(arquivo.namelist())
        compartilhados: list[str] = []
        if "xl/sharedStrings.xml" in nomes:
            for item in _xml(_ler_do_zip(arquivo, "xl/sharedStrings.xml", lidos)):
                compartilhados.append("".join(t.text or "" for t in item.iter() if _local(t.tag) == "t"))
        destinos = {}
        if "xl/_rels/workbook.xml.rels" in nomes:
            for rel in _xml(_ler_do_zip(arquivo, "xl/_rels/workbook.xml.rels", lidos)):
                alvo = rel.get("Target", "")
                alvo = alvo.lstrip("/") if alvo.startswith("/") else "xl/" + alvo
                destinos[rel.get("Id")] = alvo
        livro = _xml(_ler_do_zip(arquivo, "xl/workbook.xml", lidos))
        for aba in (e for e in livro.iter() if _local(e.tag) == "sheet"):
            caminho = destinos.get(aba.get(_REL))
            if not caminho or caminho not in nomes:
                continue
            grupo = f"aba {aba.get('name') or '?'}"
            for linha in (e for e in _xml(_ler_do_zip(arquivo, caminho, lidos)).iter() if _local(e.tag) == "row"):
                valores: dict[int, str] = {}
                for celula in (c for c in linha if _local(c.tag) == "c"):
                    tipo = celula.get("t")
                    if tipo == "inlineStr":
                        valor = "".join(t.text or "" for t in celula.iter() if _local(t.tag) == "t")
                    else:
                        v = next((x.text for x in celula if _local(x.tag) == "v"), None)
                        if v is None:
                            continue
                        if tipo == "s":
                            try:
                                valor = compartilhados[int(v)]
                            except (ValueError, IndexError):
                                continue
                        else:
                            valor = v
                    if valor.strip():
                        valores[_coluna(celula.get("r", ""))] = valor.strip()
                if valores:
                    texto = " | ".join(valores[c] for c in sorted(valores))
                    numero = int(linha.get("r") or len(unidades) + 1)
                    unidades.append(Unidade("linha", numero, texto, grupo))
    return Extraido(None, unidades)


# Leitores de PDF que a empresa pode escolher (Configurações > Conhecimento).
# Todos devolvem uma Unidade("página", n, texto) por página com texto, para
# os trechos e as citações não mudarem com o leitor. PyMuPDF fica de fora
# (AGPL). Um leitor que falha não troca sozinho para outro.
LEITORES_PDF = ("pypdf", "pdfminer", "pypdfium2")
LEITOR_PDF_PADRAO = "pypdf"

_PDF_INDISPONIVEL = "Leitura de PDF indisponível neste servidor."
_PDF_COM_SENHA = "PDF protegido por senha."
_PDF_CORROMPIDO = "PDF corrompido ou não suportado."


def _paginas(textos) -> Extraido:
    unidades = []
    for numero, texto in enumerate(textos, start=1):
        # Sem \x00: alguns PDFs trazem, e o PostgreSQL não grava.
        texto = (texto or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if texto:
            unidades.append(Unidade("página", numero, texto))
    return Extraido(None, unidades)


def _pdf_pypdf(conteudo: bytes) -> Extraido:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as erro:
        raise ExtracaoFalhou(_PDF_INDISPONIVEL) from erro
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        if leitor.is_encrypted:
            raise ExtracaoFalhou(_PDF_COM_SENHA)
        return _paginas(pagina.extract_text() for pagina in leitor.pages)
    except ExtracaoFalhou:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as erro:
        raise ExtracaoFalhou(_PDF_CORROMPIDO) from erro


def _pdf_pdfminer(conteudo: bytes) -> Extraido:
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer
        from pdfminer.pdfdocument import PDFEncryptionError
        from pdfminer.psexceptions import PSException
    except ImportError as erro:
        raise ExtracaoFalhou(_PDF_INDISPONIVEL) from erro
    try:
        textos = []
        for pagina in extract_pages(io.BytesIO(conteudo)):
            textos.append("".join(e.get_text() for e in pagina if isinstance(e, LTTextContainer)))
        return _paginas(textos)
    except PDFEncryptionError as erro:
        raise ExtracaoFalhou(_PDF_COM_SENHA) from erro
    except (PSException, ValueError, KeyError, TypeError, OSError, AssertionError) as erro:
        raise ExtracaoFalhou(_PDF_CORROMPIDO) from erro


_PDFIUM_ERRO_DE_SENHA = 4  # FPDF_ERR_PASSWORD


def _pdf_pypdfium2(conteudo: bytes) -> Extraido:
    try:
        import pypdfium2 as pdfium
    except ImportError as erro:
        raise ExtracaoFalhou(_PDF_INDISPONIVEL) from erro
    try:
        documento = pdfium.PdfDocument(conteudo)
    except pdfium.PdfiumError as erro:
        if getattr(erro, "err_code", None) == _PDFIUM_ERRO_DE_SENHA:
            raise ExtracaoFalhou(_PDF_COM_SENHA) from erro
        raise ExtracaoFalhou(_PDF_CORROMPIDO) from erro
    try:
        textos = []
        for pagina in documento:
            try:
                camada = pagina.get_textpage()
                try:
                    textos.append(camada.get_text_bounded())
                finally:
                    camada.close()
            finally:
                pagina.close()
        return _paginas(textos)
    except (pdfium.PdfiumError, ValueError, OSError) as erro:
        raise ExtracaoFalhou(_PDF_CORROMPIDO) from erro
    finally:
        documento.close()


_LEITORES = {"pypdf": _pdf_pypdf, "pdfminer": _pdf_pdfminer, "pypdfium2": _pdf_pypdfium2}


def _pdf(conteudo: bytes, leitor: str = LEITOR_PDF_PADRAO) -> Extraido:
    ler = _LEITORES.get(leitor)
    if ler is None:
        raise ExtracaoFalhou("Leitor de PDF desconhecido.")
    return ler(conteudo)


def extrair(tipo: str, conteudo: bytes, *, leitor_pdf: str = LEITOR_PDF_PADRAO) -> Extraido:
    """Lê o documento já com tipo conhecido. Lança ExtracaoFalhou.

    leitor_pdf só vale para PDF; os outros tipos têm um leitor só.
    """

    try:
        if tipo == "pdf":
            return _pdf(conteudo, leitor_pdf)
        if tipo == "docx":
            return _docx(conteudo)
        if tipo == "xlsx":
            return _xlsx(conteudo)
    except (zipfile.BadZipFile, KeyError) as erro:
        raise ExtracaoFalhou("Documento corrompido.") from erro
    texto = _texto_decodificado(conteudo)
    if texto is None:
        raise ExtracaoFalhou("Conteúdo binário.")
    if tipo == "html":
        return _html(texto)
    return Extraido(None, _linhas(texto))


def _rotulo(unidades: list[Unidade]) -> str:
    primeira, ultima = unidades[0], unidades[-1]
    prefixo = f"{primeira.grupo}, " if primeira.grupo else ""
    if primeira.numero == ultima.numero:
        return f"{prefixo}{primeira.tipo} {primeira.numero}"[:120]
    plural = _ROTULOS.get(primeira.tipo, primeira.tipo)
    return f"{prefixo}{plural} {primeira.numero}-{ultima.numero}"[:120]


def _cauda(texto: str, tamanho: int) -> str:
    if tamanho <= 0 or len(texto) <= tamanho:
        return "" if tamanho <= 0 else texto
    cauda = texto[-tamanho:]
    espaco = cauda.find(" ")
    return cauda[espaco + 1:] if 0 <= espaco < len(cauda) - 1 else cauda


def quebrar(unidades: list[Unidade], tamanho: int, sobreposicao: int) -> list[Trecho]:
    """
    Junta unidades seguidas até `tamanho` caracteres. O trecho seguinte
    começa com o fim do anterior (`sobreposicao`). Nunca mistura abas.
    Uma unidade maior que `tamanho` é cortada em pedaços.
    """

    trechos: list[Trecho] = []
    atuais: list[Unidade] = []
    texto = ""

    def fechar():
        nonlocal atuais, texto
        if atuais and texto.strip():
            trechos.append(Trecho(_rotulo(atuais), texto.strip()))
        atuais, texto = [], ""

    for unidade in unidades:
        if atuais and unidade.grupo != atuais[0].grupo:
            fechar()
        if len(unidade.texto) > tamanho:
            fechar()
            passo = max(tamanho - sobreposicao, 1)
            for inicio in range(0, len(unidade.texto), passo):
                pedaco = unidade.texto[inicio:inicio + tamanho]
                trechos.append(Trecho(_rotulo([unidade]), pedaco.strip()))
                if inicio + tamanho >= len(unidade.texto):
                    break
            continue
        juntado = f"{texto}\n{unidade.texto}" if texto else unidade.texto
        if atuais and len(juntado) > tamanho:
            anterior = texto
            fechar()
            cauda = _cauda(anterior, sobreposicao)
            texto = f"{cauda}\n{unidade.texto}" if cauda else unidade.texto
            atuais = [unidade]
        else:
            texto = juntado
            atuais.append(unidade)
    fechar()
    return [t for t in trechos if t.text]
