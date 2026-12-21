"""Relatórios do uso da IA: por execução e por período.

Medido e estimado ficam em totais separados e nunca se somam.
Chamada de origem desconhecida só conta como chamada: nunca vira 0.
Custo é somado por moeda, e só das chamadas que têm custo; as outras
contam em `calls_without_cost`. O custo gravado nunca é recalculado.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from models import BaboonAiUsage, BaboonAssistant

CAMPOS_DE_TOKEN = (
    "input_tokens", "input_uncached_tokens", "cache_read_tokens", "cache_write_tokens",
    "output_tokens", "reasoning_tokens",
)
MAX_DIAS = 366


def _tokens_vazios() -> dict:
    return {"calls": 0, **{campo: 0 for campo in CAMPOS_DE_TOKEN}}


def totais(linhas, *, com_custo: bool) -> dict:
    medido, estimado = _tokens_vazios(), _tokens_vazios()
    desconhecido = sem_custo = 0
    custos: dict[str, Decimal] = {}
    for linha in linhas:
        if linha.origin == "medido":
            alvo = medido
        elif linha.origin == "estimado":
            alvo = estimado
        else:
            alvo = None
            desconhecido += 1
        if alvo is not None:
            alvo["calls"] += 1
            for campo in CAMPOS_DE_TOKEN:
                alvo[campo] += getattr(linha, campo) or 0
        if linha.cost is None or not linha.currency:
            sem_custo += 1
        else:
            custos[linha.currency] = custos.get(linha.currency, Decimal(0)) + Decimal(linha.cost)
    return {
        "calls": len(linhas),
        "measured": medido,
        "estimated": estimado,
        "unknown_calls": desconhecido,
        "calls_without_cost": sem_custo,
        "costs": [
            {"currency": moeda, "amount": valor} for moeda, valor in sorted(custos.items())
        ] if com_custo else [],
    }


def _chamada(linha: BaboonAiUsage, *, com_custo: bool) -> dict:
    return {
        "id": linha.id,
        "kind": linha.kind,
        "attempt": linha.attempt,
        "provider_name": linha.provider_name,
        "model_requested": linha.model_requested,
        "model_used": linha.model_used,
        "origin": linha.origin,
        **{campo: getattr(linha, campo) for campo in CAMPOS_DE_TOKEN},
        "cost": linha.cost if com_custo else None,
        "currency": linha.currency if com_custo else None,
        "no_cost_reason": linha.no_cost_reason if com_custo else None,
        "input_parts": linha.input_parts,
        "strategy": linha.strategy,
        "created_at": linha.created_at,
    }


def uso_da_execucao(db: Session, run_id: int, *, com_custo: bool) -> dict:
    linhas = (
        db.query(BaboonAiUsage).filter(BaboonAiUsage.run_id == run_id)
        .order_by(BaboonAiUsage.created_at, BaboonAiUsage.id).all()
    )
    return {
        "cost_visible": bool(com_custo),
        "calls": [_chamada(linha, com_custo=com_custo) for linha in linhas],
        "totals": totais(linhas, com_custo=com_custo),
    }


def resumo(db: Session, *, dias: int = 30, assistant_id: int | None = None, agora=None) -> dict:
    """Uso dos últimos `dias` (gravado em UTC), agrupado por agente, provedor e modelo."""

    dias = max(1, min(int(dias), MAX_DIAS))
    fim = agora or datetime.now(UTC).replace(tzinfo=None)
    inicio = fim - timedelta(days=dias)
    consulta = db.query(BaboonAiUsage).filter(BaboonAiUsage.created_at >= inicio, BaboonAiUsage.created_at <= fim)
    if assistant_id is not None:
        consulta = consulta.filter(BaboonAiUsage.assistant_id == assistant_id)
    linhas = consulta.order_by(BaboonAiUsage.id).all()
    nomes = dict(
        db.query(BaboonAssistant.id, BaboonAssistant.name)
        .filter(BaboonAssistant.id.in_({l.assistant_id for l in linhas if l.assistant_id is not None}))
        .all()
    ) if linhas else {}
    grupos: dict[tuple, list] = {}
    for linha in linhas:
        chave = (linha.assistant_id, linha.provider_name, linha.model_used or linha.model_requested)
        grupos.setdefault(chave, []).append(linha)
    return {
        "days": dias,
        "start": inicio,
        "end": fim,
        "totals": totais(linhas, com_custo=True),
        "groups": [
            {
                "assistant_id": agente, "assistant_name": nomes.get(agente),
                "provider_name": provedor, "model": modelo,
                "totals": totais(itens, com_custo=True),
            }
            for (agente, provedor, modelo), itens in sorted(
                grupos.items(), key=lambda par: (-len(par[1]), str(par[0][1]), str(par[0][2]))
            )
        ],
    }
