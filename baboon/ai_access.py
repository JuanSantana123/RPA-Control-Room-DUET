"""Quem pode ver, criar e gerenciar as ferramentas e as conexões de IA.

- AITools: Fontes, Servidores MCP e Leitores de PDF. Com "create", a pessoa
  edita, testa e exclui só o que ela criou; com "manage", o de todos.
- AIConnections: Provedores de IA e Bancos de vetores.

"manage" inclui "create", que inclui "view". Assistants:manage inclui tudo:
quem já gerenciava os Agentes não perde nada.
"""

from sqlalchemy.orm import Session

from auth.permissions import usuario_tem_permissao
from models import User

FERRAMENTAS = "AITools"
CONEXOES = "AIConnections"

# Para cada ação, as permissões que a liberam.
_INCLUI = {"view": ("view", "create", "manage"), "create": ("create", "manage"), "manage": ("manage",)}


def pode(db: Session, usuario: User, recurso: str, acao: str) -> bool:
    return usuario_tem_permissao(usuario, db, "Assistants", "manage") or any(
        usuario_tem_permissao(usuario, db, recurso, aceita) for aceita in _INCLUI[acao]
    )


def pode_editar(db: Session, usuario: User, item) -> bool:
    """Fonte, servidor MCP ou leitor de PDF. Item sem dono é só de quem gerencia."""

    if pode(db, usuario, FERRAMENTAS, "manage"):
        return True
    return (
        item.created_by_user_id is not None
        and item.created_by_user_id == usuario.id
        and pode(db, usuario, FERRAMENTAS, "create")
    )
