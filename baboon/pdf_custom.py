"""Leitor de PDF do próprio cliente, enviado em ZIP.

O cliente escreve leitor.py com ler(arquivo, contexto) e, se precisar,
requirements.txt. O SAVANNAZ não traz nenhum OCR pronto: este módulo só
guarda o ZIP, junta o fonte.py que o Cheetah sabe rodar e entrega a uma
máquina de IA, que instala num ambiente separado. Nunca roda no Lion.

- arquivo: caminho do PDF numa pasta temporária da máquina.
- contexto["pasta"]: essa pasta, para rascunhos; é apagada no fim.
- devolve uma lista com o texto de cada página.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import io
import zipfile

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from baboon import ai_access, ai_remote, knowledge_extract, pdf_remote, sources
from baboon import assistants_service as service
from baboon.sources import SourceError
from core.db_wait import soltar_banco
from models import BaboonAssistantSettings, BaboonPdfReaderPackage, BaboonSourceVersion, User

ARQUIVO_DO_LEITOR = "leitor.py"
MAX_NOME = 80
MAX_TRECHO = 600

# Compatível com Python 3.9: roda no Python da máquina de IA.
FONTE_DO_LEITOR = '''"""
Gerado pelo SAVANNAZ: entrega o PDF ao leitor.py enviado pelo cliente.
"""

import base64
import json
import os
import shutil
import tempfile

from leitor import ler


def baixar(referencia, contexto):
    pasta = tempfile.mkdtemp(prefix="leitura-")
    try:
        arquivo = os.path.join(pasta, "documento.pdf")
        with open(arquivo, "wb") as destino:
            destino.write(base64.b64decode(contexto["credencial"]["documento"]))
        paginas = ler(arquivo, {"pasta": pasta})
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
    if not isinstance(paginas, (list, tuple)) or not all(isinstance(texto, str) for texto in paginas):
        resultado = {"falha": "formato"}
    else:
        resultado = {"paginas": [texto.encode("utf-8", "replace").decode("utf-8") for texto in paginas]}
    return "pdf.json", json.dumps(resultado, ensure_ascii=False).encode("utf-8")
'''

_MENSAGENS = {
    "pacote_sem_fonte": "O ZIP precisa ter o arquivo leitor.py na raiz, fora de qualquer pasta.",
    "fonte_sintaxe": "O leitor.py tem erro de sintaxe ou não está em UTF-8.",
}


class LeitorRecusado(Exception):
    """O ZIP não serve. A mensagem pode ser exibida."""


# ============================================================
# MONTAGEM DO PACOTE
# ============================================================

def _ler_esta_certa(arvore: ast.Module) -> bool:
    funcao = None
    for no in arvore.body:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and no.name == "ler":
            funcao = no
    if not isinstance(funcao, ast.FunctionDef):
        return False
    argumentos = funcao.args
    posicionais = len(argumentos.posonlyargs) + len(argumentos.args)
    if any(padrao is None for padrao in argumentos.kw_defaults):
        return False
    return posicionais - len(argumentos.defaults) <= 2 and (posicionais >= 2 or argumentos.vararg is not None)


def _conferir(conteudo: bytes) -> ast.Module:
    try:
        return sources.conferir_zip(conteudo, ARQUIVO_DO_LEITOR)
    except SourceError as erro:
        if erro.code == "requirements_invalido" and erro.detail:
            raise LeitorRecusado(erro.detail) from None
        raise LeitorRecusado(
            _MENSAGENS.get(erro.code) or service.SOURCE_ERROR_MESSAGES.get(erro.code) or "O ZIP não pôde ser lido."
        ) from None


def montar(conteudo: bytes) -> tuple[str, bytes]:
    """(SHA-256, ZIP) pronto para o Cheetah. Não executa nada do cliente."""

    arvore = _conferir(conteudo)
    with zipfile.ZipFile(io.BytesIO(conteudo)) as enviado:
        for nome in enviado.namelist():
            # No Windows, Fonte.py e a pasta fonte/ também respondem por "import fonte".
            if nome.replace("\\", "/").split("/")[0].lower().split(".")[0] == "fonte":
                raise LeitorRecusado('O nome "fonte" é reservado: renomeie o arquivo ou a pasta fonte do ZIP.')
    if not _ler_esta_certa(arvore):
        raise LeitorRecusado("O leitor.py precisa ter a função ler(arquivo, contexto), sem async.")
    buffer = io.BytesIO(conteudo)
    with zipfile.ZipFile(buffer, "a") as arquivo:
        info = zipfile.ZipInfo("fonte.py", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        arquivo.writestr(info, FONTE_DO_LEITOR.encode("utf-8"))
    pronto = buffer.getvalue()
    # O arquivo a mais não pode passar dos limites que o Cheetah confere.
    _conferir(pronto)
    return hashlib.sha256(pronto).hexdigest(), pronto


# ============================================================
# CADASTRO
# ============================================================

def em_uso(db: Session) -> int | None:
    linha = db.get(BaboonAssistantSettings, 1)
    return linha.pdf_reader_package_id if linha is not None else None


def _serializar(db: Session, leitor: BaboonPdfReaderPackage, usado: int | None, usuario: User) -> dict:
    return {
        "id": leitor.id,
        "name": leitor.name,
        "sha256": leitor.sha256,
        "size_bytes": leitor.size_bytes,
        "created_at": leitor.created_at,
        "created_by": leitor.created_by_username,
        "in_use": leitor.id == usado,
        "can_edit": ai_access.pode_editar(db, usuario, leitor),
    }


def listar(db: Session, usuario: User) -> list[dict]:
    usado = em_uso(db)
    linhas = db.query(BaboonPdfReaderPackage).order_by(func.lower(BaboonPdfReaderPackage.name)).all()
    return [_serializar(db, linha, usado, usuario) for linha in linhas]


def _obter(db: Session, reader_id: int) -> BaboonPdfReaderPackage:
    leitor = db.get(BaboonPdfReaderPackage, reader_id)
    if leitor is None:
        raise service.AssistantServiceError(404, "Leitor de PDF não encontrado.")
    return leitor


def resumo(leitor: BaboonPdfReaderPackage) -> str:
    """Para a auditoria."""

    return f'leitor "{leitor.name}", sha256={leitor.sha256}, {leitor.size_bytes} bytes'


def enviar(db: Session, actor: User, *, name: str, content: bytes) -> dict:
    nome = " ".join((name or "").split())
    if not nome or len(nome) > MAX_NOME:
        raise service.AssistantServiceError(422, f"Informe o nome do leitor, com até {MAX_NOME} caracteres.")
    try:
        sha256, pronto = montar(content)
    except LeitorRecusado as erro:
        raise service.AssistantServiceError(422, str(erro)) from None
    if db.query(BaboonPdfReaderPackage.id).filter(
        func.lower(BaboonPdfReaderPackage.name) == nome.lower()
    ).first():
        raise service.AssistantServiceError(409, f'Um leitor com o nome "{nome}" já existe.')
    igual = db.query(BaboonPdfReaderPackage).filter_by(sha256=sha256).first()
    if igual is not None:
        raise service.AssistantServiceError(409, f'Este mesmo ZIP já foi enviado com o nome "{igual.name}".')
    ai_remote.garantir_pacote((sha256, pronto))
    leitor = BaboonPdfReaderPackage(
        name=nome, sha256=sha256, size_bytes=len(content), created_at=service._utcnow(),
        created_by_user_id=actor.id, created_by_username=actor.username[:100],
    )
    db.add(leitor)
    service.registrar_auditoria(
        db, event="pdf_reader.upload", outcome="changed", message="Leitor de PDF próprio enviado.",
        actor=actor, detail=resumo(leitor),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise service.AssistantServiceError(409, "Este leitor acabou de ser enviado por outra pessoa.") from None
    return _serializar(db, leitor, em_uso(db), actor)


def _usado_por_fonte(db: Session, sha256: str) -> bool:
    """Os pacotes das Fontes ficam na mesma pasta, pelo mesmo nome (o SHA)."""

    return db.query(BaboonSourceVersion.id).filter_by(sha256=sha256).first() is not None


def excluir(db: Session, actor: User, reader_id: int) -> None:
    leitor = _obter(db, reader_id)
    service.exigir_edicao_de_ferramenta(db, actor, leitor)
    usado = service.AssistantServiceError(
        409, "Este leitor está em uso. Escolha outro leitor de PDF, salve e exclua de novo.")
    if em_uso(db) == leitor.id:
        raise usado
    sha256 = leitor.sha256
    service.registrar_auditoria(
        db, event="pdf_reader.delete", outcome="changed", message="Leitor de PDF próprio excluído.",
        actor=actor, detail=resumo(leitor),
    )
    db.delete(leitor)
    try:
        db.commit()
    except IntegrityError:
        # Alguém escolheu este leitor neste instante.
        db.rollback()
        raise usado from None
    if _usado_por_fonte(db, sha256):
        return
    try:
        ai_remote.caminho_pacote(sha256).unlink(missing_ok=True)
    except OSError:
        pass  # Sobra só o arquivo, sem cadastro: ninguém o usa.


# ============================================================
# LEITURA
# ============================================================

def _pacote(leitor: BaboonPdfReaderPackage) -> tuple[str, bytes]:
    try:
        conteudo = ai_remote.caminho_pacote(leitor.sha256).read_bytes()
    except OSError:
        conteudo = b""
    if hashlib.sha256(conteudo).hexdigest() != leitor.sha256:
        raise pdf_remote.falhou(
            f'o pacote do leitor "{leitor.name}" sumiu ou mudou no servidor. '
            "Exclua e envie o ZIP de novo em Configurações."
        )
    return leitor.sha256, conteudo


def _rodar(
    db: Session, leitor: BaboonPdfReaderPackage, conteudo: bytes, *, timeout: float,
    fila_segundos: float | None = None,
) -> knowledge_extract.Extraido:
    pdf_remote.conferir_tamanho(conteudo)
    pacote = _pacote(leitor)
    executor = pdf_remote.criar_executor(db)
    soltar_banco(db)
    try:
        return pdf_remote._ler_saida(pdf_remote.pedir(
            executor, pacote, pdf_remote.REFERENCIA, {}, {"documento": base64.b64encode(conteudo).decode("ascii")},
            tamanho=len(conteudo), timeout=timeout, fila_segundos=fila_segundos,
        ))
    except pdf_remote.LeitorIndisponivel as erro:
        if erro.codigo not in ("importacao", "execucao"):
            raise
        acao = "carregar" if erro.codigo == "importacao" else "ler este PDF"
        # Tipo e linha ficam para o teste: quem vê isto pode não gerenciar.
        novo = pdf_remote.falhou(
            f"o leitor próprio falhou ao {acao}. Use Testar leitor em Configurações para ver onde.")
        novo.codigo, novo.detalhe = erro.codigo, erro.detalhe
        raise novo from None


def ler_pdf(
    db: Session, reader_id: int | None, conteudo: bytes, *, timeout: float, fila_segundos: float | None = None,
) -> knowledge_extract.Extraido:
    leitor = db.get(BaboonPdfReaderPackage, reader_id) if reader_id else None
    if leitor is None:
        raise pdf_remote.falhou("escolha o leitor próprio em Configurações.")
    return _rodar(db, leitor, conteudo, timeout=timeout, fila_segundos=fila_segundos)


def testar(db: Session, actor: User, reader_id: int, conteudo: bytes) -> dict:
    """Lê um PDF de quem testa sem guardar nada dele."""

    leitor = _obter(db, reader_id)
    service.exigir_edicao_de_ferramenta(db, actor, leitor)
    if b"%PDF-" not in conteudo[:1024]:
        raise service.AssistantServiceError(422, "Escolha um arquivo PDF para o teste.")
    detalhe_da_auditoria = resumo(leitor)
    tempo = service._valores_configurados(db)["pdf_reader_timeout_seconds"]
    paginas, trecho, erro, detalhe = 0, "", None, None
    try:
        lido = _rodar(db, leitor, conteudo, timeout=tempo)
        paginas = len(lido.unidades)
        trecho = "\n\n".join(unidade.texto for unidade in lido.unidades)[:MAX_TRECHO]
    except knowledge_extract.ExtracaoFalhou as falha:
        erro, detalhe = str(falha), getattr(falha, "detalhe", None)
    service.registrar_auditoria(
        db, event="pdf_reader.test", outcome="error" if erro else "allowed", message="Teste de leitor de PDF próprio.",
        actor=actor, detail=f"{detalhe_da_auditoria}; " + (detalhe or ("falhou" if erro else f"{paginas} página(s)")),
    )
    db.commit()
    return {"ok": erro is None, "pages": paginas, "preview": trecho, "error": erro, "error_detail": detalhe}
