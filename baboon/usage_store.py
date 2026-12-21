"""Grava cada chamada à IA em baboon_ai_usage.

Só números: tokens, origem, modelo, provedor, custo e ligação com a
execução. O custo usa o preço vigente na hora e nunca é recalculado.
Nunca o texto da conversa. A gravação usa uma sessão própria para não
depender do commit da pergunta, e nunca derruba a pergunta (quem chama
é usage.anotar, que engole a falha e registra no log).
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session

from baboon import assistant_runs, budget_alerts, pricing, usage
from models import BaboonAiUsage


def _inserir(db: Session, linha: BaboonAiUsage) -> None:
    with assistant_runs._sessao(db) as sessao:
        sessao.add(linha)


def gravador(
    db: Session, *, tipo: str, assistente_id: int | None = None, release_id: int | None = None,
    provedor=None, tentativa: int | None = None, estrategia: str | None = None,
) -> Callable[[usage.Medida], None]:
    """Função que grava cada chamada. `provedor` é a linha BaboonAiProvider."""

    provider_id = getattr(provedor, "id", None)
    provider_name = (getattr(provedor, "name", None) or None) and str(provedor.name)[:80]

    def gravar(medida: usage.Medida) -> None:
        atual = assistant_runs.atual()
        uso = medida.uso
        preco = None
        if medida.origem != "desconhecido":
            preco = pricing.preco_vigente(db, provider_id, medida.modelo_usado or medida.modelo_pedido)
        valor, motivo = pricing.calcular(uso, preco)
        agora = datetime.utcnow()
        _inserir(db, BaboonAiUsage(
            run_id=atual.id if atual is not None else None,
            step_id=assistant_runs.tomar_passo_ia(),
            assistant_id=assistente_id, release_id=release_id,
            provider_id=provider_id, provider_name=provider_name,
            model_requested=medida.modelo_pedido, model_used=medida.modelo_usado,
            kind="conserto_json" if medida.conserto else tipo, attempt=tentativa,
            input_tokens=uso.entrada_total, input_uncached_tokens=uso.entrada_sem_cache,
            cache_read_tokens=uso.cache_lido, cache_write_tokens=uso.cache_gravado,
            output_tokens=uso.saida, reasoning_tokens=uso.raciocinio,
            origin=medida.origem,
            price_id=getattr(preco, "id", None), cost=valor,
            currency=preco.currency if valor is not None else None,
            input_parts=medida.partes, no_cost_reason=motivo, strategy=estrategia, created_at=agora,
        ))
        # A mesma hora da linha: uso das 23:59 conta no dia dele.
        budget_alerts.conferir_depois_do_uso(db, agora)

    return gravar
