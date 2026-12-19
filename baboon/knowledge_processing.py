"""Processamento dos documentos das bases de conhecimento.

Um documento "pendente" é pego por um worker de cada vez (FOR UPDATE
SKIP LOCKED), lido (arquivo guardado ou site baixado agora), quebrado em
trechos e gravado. No PostgreSQL cada trecho ganha o vetor de busca em
português, calculado do texto já sem acento.

Falha vira status "falha" com um motivo curto para a tela; nunca leva
exceção, caminho do servidor ou corpo de resposta do site.
"""

from __future__ import annotations

import logging
import socket
import urllib.error
import urllib.request
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.orm import Session

from baboon import knowledge_extract as extracao
from baboon import pdf_reading
from baboon.assistants_service import _utcnow
from models import (
    BaboonAssistantSettings,
    BaboonKnowledgeBase,
    BaboonKnowledgeChunk,
    BaboonKnowledgeDocument,
    BaboonVectorCleanup,
)

logger = logging.getLogger("control_room")

# Processando há mais que isso = o processo caiu no meio.
TRAVADO_APOS = timedelta(minutes=30)
MAX_TENTATIVAS = 3

SITE_PADRAO = {"site_max_mb": 10, "site_timeout_seconds": 30, "site_max_redirects": 5}
USER_AGENT = "SAVANNAZ-Conhecimento/1.0"


class SiteFalhou(ValueError):
    """Site que não pôde ser lido. A mensagem vai para a tela."""


def _limites_do_site(db: Session) -> dict:
    linha = db.get(BaboonAssistantSettings, 1)
    limites = dict(SITE_PADRAO)
    if linha is not None:
        for nome in limites:
            valor = getattr(linha, nome, None)
            if valor:
                limites[nome] = int(valor)
    return limites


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
            raise SiteFalhou("O site redirecionou vezes demais.")
        if urlsplit(newurl).scheme.lower() not in ("http", "https"):
            raise SiteFalhou("O site redirecionou para um endereço que não é http ou https.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def montar_abridor(max_redirects: int):
    return urllib.request.build_opener(_Redirecionamentos(max_redirects))


def baixar_site(url: str, *, max_bytes: int, timeout: float, max_redirects: int, abridor=None) -> tuple[bytes, str]:
    """Baixa a página. Devolve (conteúdo, endereço final). Lança SiteFalhou."""

    if urlsplit(url).scheme.lower() not in ("http", "https"):
        raise SiteFalhou("Endereço precisa começar com http:// ou https://.")
    abridor = abridor or montar_abridor(max_redirects)
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    megas = max_bytes // (1024 * 1024)
    try:
        with abridor.open(pedido, timeout=timeout) as resposta:
            tamanho = resposta.headers.get("Content-Length") if resposta.headers else None
            if tamanho and tamanho.isdigit() and int(tamanho) > max_bytes:
                raise SiteFalhou(f"A página passa do limite de {megas} MB.")
            conteudo = resposta.read(max_bytes + 1)
            final = resposta.geturl() if hasattr(resposta, "geturl") else url
    except SiteFalhou:
        raise
    except urllib.error.HTTPError as erro:
        raise SiteFalhou(f"O site respondeu com erro {erro.code}.") from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError, ValueError):
        raise SiteFalhou("Não foi possível acessar o site.") from None
    if len(conteudo) > max_bytes:
        raise SiteFalhou(f"A página passa do limite de {megas} MB.")
    if not conteudo:
        raise SiteFalhou("O site devolveu uma página vazia.")
    return conteudo, final or url


def pegar_proximo(db: Session) -> BaboonKnowledgeDocument | None:
    """Marca o próximo pendente como processando (um worker por documento)."""

    documento = (
        db.query(BaboonKnowledgeDocument)
        .filter(BaboonKnowledgeDocument.status == "pendente")
        .order_by(BaboonKnowledgeDocument.id)
        .with_for_update(skip_locked=True)
        .first()
    )
    if documento is None:
        db.rollback()
        return None
    agora = _utcnow()
    documento.status, documento.status_detail = "processando", None
    documento.attempts = (documento.attempts or 0) + 1
    documento.processing_started_at, documento.updated_at = agora, agora
    db.commit()
    return documento


def reiniciar_travados(db: Session) -> int:
    """Processando há muito tempo volta a pendente (ou falha após 3 vezes)."""

    limite = _utcnow() - TRAVADO_APOS
    travados = (
        db.query(BaboonKnowledgeDocument)
        .filter(
            BaboonKnowledgeDocument.status == "processando",
            BaboonKnowledgeDocument.processing_started_at < limite,
        )
        .with_for_update(skip_locked=True)
        .all()
    )
    for documento in travados:
        if (documento.attempts or 0) >= MAX_TENTATIVAS:
            documento.status = "falha"
            documento.status_detail = "O processamento parou no meio várias vezes. Use Reprocessar."
        else:
            documento.status, documento.status_detail = "pendente", None
        documento.updated_at = _utcnow()
    db.commit()
    return len(travados)


def _conteudo(db: Session, documento: BaboonKnowledgeDocument, abridor) -> tuple[bytes, str]:
    from baboon import knowledge_service
    from baboon.assistants_service import AssistantServiceError

    if documento.kind == "arquivo":
        try:
            return knowledge_service.caminho_do_arquivo(documento.storage_key).read_bytes(), documento.title
        except (OSError, AssistantServiceError):
            raise extracao.ExtracaoFalhou("O arquivo guardado não foi encontrado. Envie de novo.") from None
    limites = _limites_do_site(db)
    conteudo, final = baixar_site(
        documento.url,
        max_bytes=limites["site_max_mb"] * 1024 * 1024,
        timeout=limites["site_timeout_seconds"],
        max_redirects=limites["site_max_redirects"],
        abridor=abridor,
    )
    return conteudo, final


def _gravar_vetores(db: Session, document_id: int) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(
        text(
            "UPDATE baboon_knowledge_chunks SET search_vector = to_tsvector('portuguese', search_text) "
            "WHERE document_id = :documento"
        ),
        {"documento": document_id},
    )


def _terminar(db: Session, document_id: int, *, status: str, detalhe: str | None, trechos=None, tipo=None,
              titulo=None, tamanho=None) -> None:
    """Grava o resultado só se o documento ainda está "processando"."""

    documento = (
        db.query(BaboonKnowledgeDocument)
        .filter(BaboonKnowledgeDocument.id == document_id)
        .with_for_update()
        .first()
    )
    if documento is None or documento.status != "processando":
        db.rollback()
        return
    db.query(BaboonKnowledgeChunk).filter(BaboonKnowledgeChunk.document_id == document_id).delete()
    for posicao, trecho in enumerate(trechos or []):
        db.add(BaboonKnowledgeChunk(
            document_id=document_id, base_id=documento.base_id, position=posicao,
            location=trecho.location, text=trecho.text, search_text=extracao.normalizar_busca(trecho.text),
        ))
    db.flush()
    _gravar_vetores(db, document_id)
    agora = _utcnow()
    documento.status, documento.status_detail = status, (detalhe[:500] if detalhe else None)
    documento.chunk_count = len(trechos or [])
    if tipo:
        documento.content_type = tipo
    if titulo:
        documento.title = titulo[:255]
    if tamanho is not None:
        documento.size_bytes = tamanho
    documento.processed_at, documento.updated_at = agora, agora
    _fila_de_vetores(db, documento, status)
    db.commit()


def _fila_de_vetores(db: Session, documento: BaboonKnowledgeDocument, status: str) -> None:
    """Trechos novos têm ids novos: com significado ligado, os vetores são refeitos."""

    base = db.get(BaboonKnowledgeBase, documento.base_id)
    ligada = bool(base is not None and base.semantic_enabled)
    tinha_vetores = documento.vector_status in ("pronta", "processando")
    documento.vector_detail, documento.vector_attempts, documento.vector_started_at = None, 0, None
    if ligada and status == "pronta":
        documento.vector_status = "pendente"
        return
    if ligada and tinha_vetores and base.vector_store_id and base.vector_generation:
        # Leitura falhou: os vetores velhos do documento não valem mais.
        from baboon.knowledge_service import nome_da_colecao

        db.add(BaboonVectorCleanup(
            vector_store_id=base.vector_store_id, document_id=documento.id, created_at=_utcnow(),
            collection=nome_da_colecao(base.id, base.vector_generation),
        ))
    documento.vector_status = "desligada"


def processar_documento(db: Session, documento: BaboonKnowledgeDocument, abridor=None) -> None:
    """Lê, quebra e grava um documento já marcado como processando."""

    document_id = documento.id
    base = db.get(BaboonKnowledgeBase, documento.base_id)
    try:
        conteudo, origem = _conteudo(db, documento, abridor)
        tipo = extracao.detectar_tipo(origem or "", conteudo)
        lido = pdf_reading.extrair(db, tipo, conteudo)
        trechos = extracao.quebrar(lido.unidades, base.chunk_size, base.chunk_overlap)
    except (extracao.ExtracaoFalhou, extracao.TipoRecusado, SiteFalhou) as erro:
        db.rollback()
        mensagem = str(erro)
        if isinstance(erro, extracao.TipoRecusado):
            mensagem = "Tipo de conteúdo não aceito. Use PDF, DOCX, XLSX, TXT, CSV, MD ou HTML."
        _terminar(db, document_id, status="falha", detalhe=mensagem)
        return
    except Exception:  # noqa: BLE001 - nunca derruba o worker
        db.rollback()
        logger.exception(
            "Falha inesperada ao processar documento de conhecimento",
            extra={"event": "knowledge_document_failed", "status": "error", "document_id": document_id},
        )
        _terminar(db, document_id, status="falha", detalhe="Erro inesperado ao ler o documento. Tente Reprocessar.")
        return
    titulo = lido.titulo if documento.kind == "site" else None
    if not trechos:
        _terminar(db, document_id, status="falha", tipo=tipo, titulo=titulo, tamanho=len(conteudo),
                  detalhe="Nenhum texto encontrado (documento escaneado, imagem ou vazio).")
        return
    _terminar(db, document_id, status="pronta", detalhe=None, trechos=trechos, tipo=tipo, titulo=titulo,
              tamanho=len(conteudo))


def processar_proximo(db: Session, abridor=None) -> bool:
    """Uma rodada: processa um pendente. Devolve se havia algum."""

    documento = pegar_proximo(db)
    if documento is None:
        return False
    processar_documento(db, documento, abridor)
    return True
