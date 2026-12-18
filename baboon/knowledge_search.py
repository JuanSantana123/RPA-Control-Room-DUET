"""Busca por palavra (e, com vetores, por significado) nas bases de conhecimento dos Agentes.

No PostgreSQL usa a busca de texto do próprio banco (dicionário
português, sobre o texto já sem acento) e ordena por relevância. Em
outro banco (testes) conta as palavras em Python.

Quem chama já decidiu quais bases a pessoa pode ler: aqui só se busca.
Documento revogado, com falha ou ainda na fila nunca aparece.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from baboon.knowledge_extract import normalizar_busca
from models import BaboonKnowledgeBase, BaboonKnowledgeChunk, BaboonKnowledgeDocument

MAX_TERMOS = 32
_PALAVRA = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Achado:
    documento_id: int
    base_id: int
    titulo: str
    local: str
    texto: str
    nota: float


def termos_da_busca(consulta: str) -> list[str]:
    """Palavras da pergunta, sem acento, sem repetir, na ordem; só letras e números."""

    vistos: list[str] = []
    for palavra in _PALAVRA.findall(normalizar_busca(consulta or "")):
        if len(palavra) >= 2 and palavra not in vistos:
            vistos.append(palavra)
        if len(vistos) >= MAX_TERMOS:
            break
    return vistos


def _ids_no_postgres(db: Session, base_id: int, termos: list[str], limite: int) -> list[tuple[int, float]]:
    # Os termos têm só [a-z0-9]: a expressão " | " não precisa de escape.
    linhas = db.execute(
        text(
            """
            SELECT c.id, ts_rank_cd(c.search_vector, q) AS nota
            FROM baboon_knowledge_chunks c
            JOIN baboon_knowledge_documents d ON d.id = c.document_id,
                 to_tsquery('portuguese', :consulta) q
            WHERE c.base_id = :base AND d.status = 'pronta' AND c.search_vector @@ q
            ORDER BY nota DESC, c.id
            LIMIT :limite
            """
        ),
        {"consulta": " | ".join(termos), "base": base_id, "limite": limite},
    ).all()
    return [(linha[0], float(linha[1])) for linha in linhas]


def _ids_em_python(db: Session, base_id: int, termos: list[str], limite: int) -> list[tuple[int, float]]:
    padroes = [re.compile(rf"\b{re.escape(t)}") for t in termos]
    linhas = (
        db.query(BaboonKnowledgeChunk.id, BaboonKnowledgeChunk.search_text)
        .join(BaboonKnowledgeDocument, BaboonKnowledgeDocument.id == BaboonKnowledgeChunk.document_id)
        .filter(BaboonKnowledgeChunk.base_id == base_id, BaboonKnowledgeDocument.status == "pronta")
        .all()
    )
    notas = []
    for chunk_id, texto in linhas:
        nota = sum(len(p.findall(texto or "")) for p in padroes)
        if nota:
            notas.append((chunk_id, float(nota)))
    notas.sort(key=lambda par: (-par[1], par[0]))
    return notas[:limite]


RRF_K = 60


def _validos_por_significado(db: Session, base_id: int, ids: list[int]) -> list[int]:
    """O banco de vetores pode estar atrasado: só vale trecho que ainda existe e está pronto."""

    if not ids:
        return []
    linhas = (
        db.query(BaboonKnowledgeChunk.id)
        .join(BaboonKnowledgeDocument, BaboonKnowledgeDocument.id == BaboonKnowledgeChunk.document_id)
        .filter(
            BaboonKnowledgeChunk.id.in_(ids),
            BaboonKnowledgeChunk.base_id == base_id,
            BaboonKnowledgeDocument.status == "pronta",
            BaboonKnowledgeDocument.vector_status == "pronta",
        )
        .all()
    )
    existem = {linha[0] for linha in linhas}
    vistos: list[int] = []
    for chunk_id in ids:
        if chunk_id in existem and chunk_id not in vistos:
            vistos.append(chunk_id)
    return vistos


def _juntar(palavra: list[tuple[int, float]], significado: list[int], limite: int) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: 1/(60 + posição) somado nas duas listas."""

    notas: dict[int, float] = {}
    for lista in ([c for c, _ in palavra], significado):
        for posicao, chunk_id in enumerate(lista, start=1):
            notas[chunk_id] = notas.get(chunk_id, 0.0) + 1.0 / (RRF_K + posicao)
    ordem = sorted(notas.items(), key=lambda par: (-par[1], par[0]))
    return ordem[:limite]


def buscar(
    db: Session, base_ids: list[int], consulta: str, significado: dict[int, list[int]] | None = None
) -> list[Achado]:
    """Os trechos mais relevantes; cada base devolve no máximo o top_k dela.

    Com "significado" (ids achados no banco de vetores, por base), junta as
    duas buscas por RRF e a nota passa a ser a da junção.
    """

    termos = termos_da_busca(consulta)
    if not base_ids or (not termos and not significado):
        return []
    no_postgres = db.get_bind().dialect.name == "postgresql"
    pares: list[tuple[int, float]] = []
    for base in db.query(BaboonKnowledgeBase).filter(BaboonKnowledgeBase.id.in_(base_ids)).order_by(BaboonKnowledgeBase.id):
        achar = _ids_no_postgres if no_postgres else _ids_em_python
        por_palavra = achar(db, base.id, termos, base.top_k) if termos else []
        if significado is None:
            pares.extend(por_palavra)
            continue
        por_significado = _validos_por_significado(db, base.id, list(significado.get(base.id) or []))
        pares.extend(_juntar(por_palavra, por_significado, base.top_k))
    if not pares:
        return []
    notas = dict(pares)
    linhas = (
        db.query(BaboonKnowledgeChunk, BaboonKnowledgeDocument)
        .join(BaboonKnowledgeDocument, BaboonKnowledgeDocument.id == BaboonKnowledgeChunk.document_id)
        .filter(BaboonKnowledgeChunk.id.in_(list(notas)))
        .all()
    )
    achados = [
        Achado(
            documento_id=documento.id, base_id=chunk.base_id, titulo=documento.title,
            local=chunk.location or "", texto=chunk.text, nota=notas[chunk.id],
        )
        for chunk, documento in linhas
    ]
    achados.sort(key=lambda a: -a.nota)
    return achados
