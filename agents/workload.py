"""Função operacional de um Device: RPA, IA ou as duas.

A Função é administrativa e independente da conexão (online/offline),
da manutenção (`accepting_work`) e da exclusão lógica (`is_active`).

- `rpa`: recebe só execuções de robô. É o padrão de todo Device.
- `ai`: roda só fontes dos Assistentes. Nunca recebe robô.
- `rpa_ai`: faz as duas coisas. Um robô pesado pode deixar o chat lento,
  por isso a tela mostra um aviso.

Todo lugar que escolhe ou valida um Device para robô usa
`ROBOT_ROLES`/`aceita_robo` daqui, para a regra não divergir.
"""

from typing import Literal

WorkloadRole = Literal["rpa", "ai", "rpa_ai"]

WORKLOAD_ROLES: tuple[str, ...] = ("rpa", "ai", "rpa_ai")
DEFAULT_WORKLOAD_ROLE = "rpa"

# Funções que aceitam execução de robô.
ROBOT_ROLES: tuple[str, ...] = ("rpa", "rpa_ai")

# Funções que rodam fontes dos Assistentes.
AI_ROLES: tuple[str, ...] = ("ai", "rpa_ai")

ROBOT_ROLE_REJECTED_MESSAGE = (
    "Este Device é exclusivo para IA e não executa robôs."
)


def aceita_robo(role: str | None) -> bool:
    """True quando a Função permite execução de robô.

    Um valor ausente é tratado como o padrão (`rpa`), o mesmo que a
    migração grava em Devices antigos.
    """

    return (role or DEFAULT_WORKLOAD_ROLE) in ROBOT_ROLES


def aceita_ia(role: str | None) -> bool:
    """True quando a Função permite rodar fontes dos Assistentes."""

    return (role or DEFAULT_WORKLOAD_ROLE) in AI_ROLES
