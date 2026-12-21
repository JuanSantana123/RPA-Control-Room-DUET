"""Vetores das bases de conhecimento com "Buscar também por significado".

- Documento lido numa base com significado ligado fica com vetor "pendente".
- O worker pega um por vez (FOR UPDATE SKIP LOCKED), gera os vetores dos
  trechos pelo provedor de embeddings da base (a chamada sai pela máquina
  de IA) e grava no banco de vetores da base.
- Nenhuma chamada de rede acontece com o banco principal preso: o banco é
  solto antes e conferido de novo depois. Se a base trocou de modelo ou
  de banco, ou o documento foi revogado no meio, o que foi gerado é
  descartado ou mandado para a limpeza.
- A limpeza apaga coleções e documentos que deixaram de valer.
- Na pergunta, ids_por_significado gera o vetor da pergunta uma vez por
  modelo e busca em cada base. Falha vira aviso: a busca por palavra
  continua.

Detalhes que vão para a tela são curtos e nunca levam chave, caminho do
servidor ou corpo de resposta.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from baboon import ai_remote, embedding_provider, usage, usage_store, vector_stores
from baboon.ai_provider import ProviderError
from baboon.assistants_service import _provedor_com_chave, _utcnow, mensagem_do_provedor
from baboon.knowledge_service import nome_da_colecao
from core.db_wait import soltar_banco
from models import (
    BaboonAiProvider,
    BaboonKnowledgeBase,
    BaboonKnowledgeChunk,
    BaboonKnowledgeDocument,
    BaboonVectorCleanup,
    BaboonVectorStore,
)

logger = logging.getLogger("control_room")

# Processando há mais que isso = o processo caiu no meio.
TRAVADO_APOS = timedelta(minutes=30)
MAX_TENTATIVAS = 3
# Depois de uma falha, a próxima tentativa espera isso.
ESPERA_ENTRE_TENTATIVAS = timedelta(minutes=2)
MAX_TENTATIVAS_LIMPEZA = 20
LIMPEZAS_POR_RODADA = 50
VETORES_POR_RODADA = 20

AVISO_SEM_SIGNIFICADO = "Busca por significado indisponível agora: a busca foi só por palavra."


class _Descartado(Exception):
    """A base ou o documento mudou no meio: o que foi gerado não vale mais."""


@dataclass
class Significado:
    """Trechos achados por significado, em ordem, por base."""

    ids: dict[int, list[int]] = field(default_factory=dict)
    aviso: str | None = None


def _detalhe(texto: str) -> str:
    return texto[:500]


def _motivo(erro: Exception) -> str:
    if isinstance(erro, ProviderError):
        return mensagem_do_provedor(erro, para_quem_configura=False)
    if isinstance(erro, vector_stores.VectorStoreError):
        return str(erro.message)
    return "Erro inesperado ao gerar os vetores."


# ---------------------------------------------------------------- fila


def _fila(db: Session):
    return (
        db.query(BaboonKnowledgeDocument)
        .join(BaboonKnowledgeBase, BaboonKnowledgeBase.id == BaboonKnowledgeDocument.base_id)
        .filter(
            BaboonKnowledgeDocument.status == "pronta",
            BaboonKnowledgeBase.semantic_enabled.is_(True),
        )
    )


def pegar_proximo_vetor(db: Session, pulados: set[int] | None = None) -> tuple[int, int, int] | None:
    """Marca o próximo documento como processando: (documento, base, geração)."""

    agora = _utcnow()
    consulta = _fila(db).filter(
        BaboonKnowledgeDocument.vector_status == "pendente",
        or_(
            BaboonKnowledgeDocument.vector_attempts == 0,
            BaboonKnowledgeDocument.vector_attempts.is_(None),
            BaboonKnowledgeDocument.vector_started_at.is_(None),
            BaboonKnowledgeDocument.vector_started_at <= agora - ESPERA_ENTRE_TENTATIVAS,
        ),
    )
    if pulados:
        consulta = consulta.filter(BaboonKnowledgeDocument.id.notin_(pulados))
    documento = (
        consulta.order_by(BaboonKnowledgeDocument.id)
        .with_for_update(skip_locked=True, of=BaboonKnowledgeDocument)
        .first()
    )
    if documento is None:
        db.rollback()
        return None
    base = db.get(BaboonKnowledgeBase, documento.base_id)
    documento.vector_status = "processando"
    documento.vector_attempts = (documento.vector_attempts or 0) + 1
    documento.vector_started_at = agora
    resultado = (documento.id, base.id, base.vector_generation or 0)
    db.commit()
    return resultado


def reiniciar_vetores_travados(db: Session) -> int:
    """Processando há muito tempo volta para a fila, ou falha depois de 3."""

    limite = _utcnow() - TRAVADO_APOS
    travados = (
        db.query(BaboonKnowledgeDocument)
        .filter(
            BaboonKnowledgeDocument.vector_status == "processando",
            BaboonKnowledgeDocument.vector_started_at < limite,
        )
        .with_for_update(skip_locked=True)
        .all()
    )
    for documento in travados:
        if (documento.vector_attempts or 0) >= MAX_TENTATIVAS:
            documento.vector_status = "falha"
            documento.vector_detail = "A geração dos vetores parou no meio três vezes."
        else:
            documento.vector_status = "pendente"
            documento.vector_detail = "A geração dos vetores parou no meio; vai tentar de novo."
    db.commit()
    return len(travados)


# ---------------------------------------------------------------- gravar


def _ainda_vale(db: Session, document_id: int, base_id: int, geracao: int, *, travar: bool):
    consulta = db.query(BaboonKnowledgeDocument).filter(BaboonKnowledgeDocument.id == document_id)
    if travar:
        consulta = consulta.with_for_update()
    documento = consulta.first()
    base = db.get(BaboonKnowledgeBase, base_id)
    if (
        documento is None
        or base is None
        or documento.status != "pronta"
        or documento.vector_status != "processando"
        or not base.semantic_enabled
        or (base.vector_generation or 0) != geracao
    ):
        return None, base
    return documento, base


def _gravador_de_vetores(db: Session, provedor):
    """Cada lote de vetores vira uma linha de uso do tipo "embeddings".
    Montado antes de soltar o banco: lê o id e o nome do provedor agora."""

    return usage_store.gravador(db, tipo="embeddings", provedor=provedor)


def _gerar(db: Session, provedor, usado, modelo: str, textos: list[str], transporte, gravar=None) -> list[list[float]]:
    with usage.gravando(gravar or _gravador_de_vetores(db, provedor)):
        return embedding_provider.gerar_vetores(
            usado.template, usado.api_key, modelo, usado.base_url, textos, tipo="documento", transport=transporte,
        )


def _voltar(db: Session, document_id: int, *, falhou: bool, detalhe: str, contar: bool = True) -> None:
    documento = (
        db.query(BaboonKnowledgeDocument)
        .filter(BaboonKnowledgeDocument.id == document_id)
        .with_for_update()
        .first()
    )
    if documento is None or documento.vector_status != "processando":
        db.rollback()
        return
    if not contar:
        documento.vector_attempts = max((documento.vector_attempts or 1) - 1, 0)
    tentativa = documento.vector_attempts or 0
    if falhou or tentativa >= MAX_TENTATIVAS:
        documento.vector_status = "falha"
        documento.vector_detail = _detalhe(detalhe)
    else:
        documento.vector_status = "pendente"
        documento.vector_detail = _detalhe(
            f"Tentativa {tentativa} de {MAX_TENTATIVAS} falhou: {detalhe}" if contar else detalhe
        )
    db.commit()


def vetorizar_documento(db: Session, document_id: int, base_id: int, geracao: int) -> None:
    """Gera e grava os vetores de um documento já marcado como processando."""

    documento, base = _ainda_vale(db, document_id, base_id, geracao, travar=False)
    if documento is None:
        db.rollback()
        return
    colecao = nome_da_colecao(base.id, geracao)
    modelo = base.embedding_model
    provedor = db.get(BaboonAiProvider, base.embedding_provider_id) if base.embedding_provider_id else None
    store = db.get(BaboonVectorStore, base.vector_store_id) if base.vector_store_id else None
    if provedor is None or store is None:
        _voltar(db, document_id, falhou=True, detalhe="A base está sem provedor de embeddings ou sem banco de vetores.")
        return
    trechos = (
        db.query(BaboonKnowledgeChunk.id, BaboonKnowledgeChunk.text)
        .filter(BaboonKnowledgeChunk.document_id == document_id)
        .order_by(BaboonKnowledgeChunk.position)
        .all()
    )
    dimensoes_da_base = base.embedding_dimensions
    try:
        banco = vector_stores.abrir(db, store)
    except vector_stores.VectorStoreError as erro:
        # Banco fora: não é culpa do documento, não gasta tentativa.
        _voltar(db, document_id, falhou=False, detalhe=f"Banco de vetores indisponível: {erro.message}", contar=False)
        return
    try:
        usado = _provedor_com_chave(db, provedor)
        transporte = ai_remote.criar_transporte(db)
        gravar = _gravador_de_vetores(db, provedor)
        soltar_banco(db)
        vetores = _gerar(db, provedor, usado, modelo, [texto for _, texto in trechos], transporte, gravar) if trechos else []
        tamanhos = {len(v) for v in vetores}
        if len(tamanhos) > 1:
            raise vector_stores.VectorStoreError("dimensoes", "Os vetores vieram com dimensões diferentes.")
        dimensoes = tamanhos.pop() if tamanhos else dimensoes_da_base
        if dimensoes_da_base and dimensoes and dimensoes != dimensoes_da_base:
            _voltar(db, document_id, falhou=True, detalhe=(
                f"O modelo devolveu vetores de {dimensoes} dimensões, mas a base usa {dimensoes_da_base}. "
                "Confira o modelo de embeddings da base."
            ))
            return
        if dimensoes and not dimensoes_da_base:
            _fixar_dimensoes(db, base_id, geracao, dimensoes)
        documento, base = _ainda_vale(db, document_id, base_id, geracao, travar=False)
        if documento is None:
            raise _Descartado()
        soltar_banco(db)
        if dimensoes:
            banco.criar_colecao(colecao, dimensoes)
        banco.apagar_documento(colecao, document_id)
        if vetores:
            banco.gravar(colecao, [
                vector_stores.Ponto(chunk_id=chunk_id, document_id=document_id, vetor=vetor)
                for (chunk_id, _), vetor in zip(trechos, vetores)
            ])
    except _Descartado:
        db.rollback()
        return
    except (ProviderError, vector_stores.VectorStoreError) as erro:
        db.rollback()
        _voltar(db, document_id, falhou=False, detalhe=_motivo(erro))
        return
    except Exception:  # noqa: BLE001 - nunca derruba o worker
        db.rollback()
        logger.exception("knowledge.vectors documento=%s", document_id)
        _voltar(db, document_id, falhou=False, detalhe=_motivo(RuntimeError()))
        return
    _concluir(db, document_id, base_id, geracao, store.id, colecao)


def _fixar_dimensoes(db: Session, base_id: int, geracao: int, dimensoes: int) -> None:
    base = (
        db.query(BaboonKnowledgeBase).filter(BaboonKnowledgeBase.id == base_id).with_for_update().first()
    )
    if base is not None and (base.vector_generation or 0) == geracao and not base.embedding_dimensions:
        base.embedding_dimensions = dimensoes
    db.commit()


def _concluir(db: Session, document_id: int, base_id: int, geracao: int, store_id: int, colecao: str) -> None:
    documento, _ = _ainda_vale(db, document_id, base_id, geracao, travar=True)
    if documento is None:
        # Mudou enquanto gravava: os vetores gravados vão para a limpeza.
        db.add(BaboonVectorCleanup(
            vector_store_id=store_id, collection=colecao, document_id=document_id, created_at=_utcnow(),
        ))
        db.commit()
        return
    # Limpeza antiga deste documento apagaria os vetores novos.
    db.query(BaboonVectorCleanup).filter(
        BaboonVectorCleanup.vector_store_id == store_id,
        BaboonVectorCleanup.collection == colecao,
        BaboonVectorCleanup.document_id == document_id,
    ).delete(synchronize_session=False)
    documento.vector_status, documento.vector_detail = "pronta", None
    db.commit()


def processar_vetores(db: Session, limite: int = VETORES_POR_RODADA, continuar=None) -> int:
    """Uma rodada: devolve quantos documentos foram pegos."""

    pulados: set[int] = set()
    feitos = 0
    while feitos < limite and (continuar is None or continuar()):
        pego = pegar_proximo_vetor(db, pulados)
        if pego is None:
            break
        document_id, base_id, geracao = pego
        pulados.add(document_id)
        feitos += 1
        vetorizar_documento(db, document_id, base_id, geracao)
    return feitos


# ---------------------------------------------------------------- limpeza


def processar_limpezas(db: Session, limite: int = LIMPEZAS_POR_RODADA) -> int:
    """Apaga coleções e documentos que deixaram de valer. Devolve quantas apagou."""

    linhas = (
        db.query(BaboonVectorCleanup)
        .filter(BaboonVectorCleanup.attempts < MAX_TENTATIVAS_LIMPEZA)
        .order_by(BaboonVectorCleanup.created_at, BaboonVectorCleanup.id)
        .limit(limite)
        .all()
    )
    pedidos = [(l.id, l.vector_store_id, l.collection, l.document_id) for l in linhas]
    feitas = 0
    for linha_id, store_id, colecao, document_id in pedidos:
        store = db.get(BaboonVectorStore, store_id)
        if store is None:
            continue
        try:
            banco = vector_stores.abrir(db, store)
        except vector_stores.VectorStoreError:
            # Banco fora: tenta na próxima, sem contar.
            continue
        soltar_banco(db)
        try:
            if document_id is None:
                banco.apagar_colecao(colecao)
            else:
                banco.apagar_documento(colecao, document_id)
        except Exception as erro:  # noqa: BLE001 - nunca derruba o worker
            motivo = erro.message if isinstance(erro, vector_stores.VectorStoreError) else "Erro inesperado."
            linha = db.get(BaboonVectorCleanup, linha_id)
            if linha is not None:
                linha.attempts = (linha.attempts or 0) + 1
                linha.last_error = str(motivo)[:300]
            db.commit()
            continue
        db.query(BaboonVectorCleanup).filter(BaboonVectorCleanup.id == linha_id).delete(synchronize_session=False)
        db.commit()
        feitas += 1
    return feitas


# ---------------------------------------------------------------- busca


def ids_por_significado(db: Session, base_ids: list[int], texto: str) -> Significado:
    """Trechos mais parecidos com a pergunta, por base. Nunca levanta."""

    bases = [
        b for b in db.query(BaboonKnowledgeBase).filter(BaboonKnowledgeBase.id.in_(base_ids or [-1])).all()
        if b.semantic_enabled and b.embedding_dimensions and b.embedding_provider_id and b.vector_store_id
    ]
    if not bases or not (texto or "").strip():
        return Significado()
    grupos: dict[tuple[int, str], list] = {}
    for base in sorted(bases, key=lambda b: b.id):
        grupos.setdefault((base.embedding_provider_id, base.embedding_model), []).append(base)
    resultado = Significado()
    falhou = False
    for (provider_id, modelo), do_grupo in grupos.items():
        try:
            provedor = db.get(BaboonAiProvider, provider_id)
            if provedor is None:
                raise vector_stores.VectorStoreError("sem_provedor", "Provedor de embeddings excluído.")
            planos = []
            for base in do_grupo:
                store = db.get(BaboonVectorStore, base.vector_store_id)
                if store is None:
                    raise vector_stores.VectorStoreError("sem_banco", "Banco de vetores excluído.")
                planos.append((base.id, nome_da_colecao(base.id, base.vector_generation or 0),
                               int(base.top_k or 5), vector_stores.abrir(db, store)))
            usado = _provedor_com_chave(db, provedor)
            transporte = ai_remote.criar_transporte(db)
            gravar = _gravador_de_vetores(db, provedor)
            soltar_banco(db)
            with usage.gravando(gravar):
                (vetor,) = embedding_provider.gerar_vetores(
                    usado.template, usado.api_key, modelo, usado.base_url, [texto], tipo="pergunta",
                    transport=transporte,
                )
            for base_id, colecao, top_k, banco in planos:
                resultado.ids[base_id] = list(banco.buscar(colecao, vetor, top_k))
        except Exception as erro:  # noqa: BLE001 - a busca por palavra continua
            db.rollback()
            falhou = True
            codigo = getattr(erro, "code", type(erro).__name__)
            logger.warning("knowledge.semantic_search falhou: %s", codigo)
    if falhou:
        resultado.aviso = AVISO_SEM_SIGNIFICADO
    return resultado
