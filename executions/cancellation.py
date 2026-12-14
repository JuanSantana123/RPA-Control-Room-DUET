"""Cancelamento atômico de uma execução que ainda está na fila.

Por que atômico:
    O Worker da fila faz o claim queued -> running. Ler o status e
    depois gravar "cancelled" deixaria uma janela em que o Worker já
    despachou o robô e o cancelamento sobrescreve o estado real.

    Aqui o UPDATE só acontece com "WHERE status = 'queued'". Se o
    Worker ganhou a corrida, nenhuma linha muda e quem chamou recebe
    o status atual.

Usado pela ferramenta cancelar_execucao do MCP do Baboon. O endpoint
POST /executions/{id}/cancel continua com o fluxo dele.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from models import Execution


@dataclass(frozen=True)
class ResultadoCancelamento:
    resultado: Literal["cancelled", "not_found", "not_queued"]
    # Status atual quando a execução não estava mais na fila.
    status_atual: str | None = None


def cancelar_execucao_na_fila(
    db: Session,
    *,
    execution_id: int,
    error_message: str,
) -> ResultadoCancelamento:
    """
    Cancela a execução só se ela ainda estiver "queued" e confirma.

    finished_at segue o mesmo relógio do cancelamento pela API.
    """

    alteradas = (
        db.query(Execution)
        .filter(
            Execution.id == execution_id,
            Execution.status == "queued",
        )
        .update(
            {
                Execution.status: "cancelled",
                Execution.finished_at: datetime.now(),
                Execution.error_message: error_message,
            },
            synchronize_session=False,
        )
    )

    if alteradas == 1:
        db.commit()
        return ResultadoCancelamento("cancelled")

    db.rollback()

    status_atual = (
        db.query(Execution.status)
        .filter(Execution.id == execution_id)
        .scalar()
    )
    if status_atual is None:
        return ResultadoCancelamento("not_found")
    return ResultadoCancelamento("not_queued", status_atual)
