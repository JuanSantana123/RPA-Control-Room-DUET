"""Contratos Pydantic das variáveis globais.

As regras de conteúdo (nome, valor, comentário) ficam em
``variables/rules.py`` e voltam como HTTP 400 com mensagem PT-BR; aqui
ficam só o formato e os tipos, para a tela e o backend não divergirem.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr


class GlobalVariableUsage(BaseModel):
    robot_id: int
    robot_name: str
    versions: list[int]


class GlobalVariableItem(BaseModel):
    """``value`` é ``None`` quando ``hidden``: o valor só sai pela rota de revelar."""

    id: int
    name: str
    value: str | None
    hidden: bool
    comment: str
    created_at: datetime
    created_by_username: str | None
    updated_at: datetime
    updated_by_username: str | None
    used_by: list[GlobalVariableUsage]


class GlobalVariablesResponse(BaseModel):
    status: Literal["success"]
    variables: list[GlobalVariableItem]


class GlobalVariableMutationResponse(BaseModel):
    status: Literal["success"]
    variable: GlobalVariableItem


class GlobalVariableDeleteResponse(BaseModel):
    status: Literal["success"]
    deleted_name: str


class GlobalVariableCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: StrictStr
    value: StrictStr
    comment: StrictStr = ""
    hidden: StrictBool = False


class GlobalVariableUpdateRequest(BaseModel):
    """O nome não muda depois de criado: os Robots o leem no código.

    ``value`` e ``hidden`` ausentes mantêm o que está gravado: quem edita
    uma variável escondida não precisa ver nem redigitar o valor.
    """

    model_config = ConfigDict(extra="forbid")

    value: StrictStr | None = None
    comment: StrictStr = ""
    hidden: StrictBool | None = None


class GlobalVariableDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_name: StrictStr


class GlobalVariableRevealResponse(BaseModel):
    status: Literal["success"]
    name: str
    value: str


class GlobalVariableEventItem(BaseModel):
    """Com ``hidden``, ``old_value`` e ``new_value`` vêm sempre ``None``."""

    action: Literal["created", "updated", "deleted", "revealed"]
    hidden: bool
    old_value: str | None
    new_value: str | None
    old_comment: str | None
    new_comment: str | None
    username: str | None
    created_at: datetime


class GlobalVariableHistoryResponse(BaseModel):
    status: Literal["success"]
    events: list[GlobalVariableEventItem]


# Mesmo formato de ``variables/rules.py``: o pedido do Cheetah não aceita
# textos longos nem quebras de linha, que iriam parar nos logs.
AgentVariableName = Annotated[
    StrictStr, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
]


class AgentVariablesRequest(BaseModel):
    """Pedido do Cheetah pelas variáveis de uma execução.

    Sem ``names``, o Lion devolve todas as variáveis que o código do Robot
    lê (lista gravada na publicação ou na execução de Development). Com
    ``names`` (Cheetah 1.0.11), só esses, que precisam estar na lista.
    """

    model_config = ConfigDict(extra="forbid")

    execution_id: int = Field(strict=True)
    names: list[AgentVariableName] | None = Field(default=None, min_length=1, max_length=200)


class AgentVariablesResponse(BaseModel):
    status: Literal["success"]
    variables: dict[str, str]
