# ============================================================
# API - VARIÁVEIS GLOBAIS
# ============================================================
#
# /variables            sessão normal de usuário + RBAC Variables.
# /vault/agent/variables  autenticação técnica do Cheetah por
#                         agent_token (ver variables_agent_router).
#
# Regras de negócio: variables/service.py
# Contratos:         schemas/variables.py
# ============================================================

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth.dependencies import get_usuario_atual
from auth.permissions import require_permission, usuario_tem_permissao
from vault.agent_auth import validar_agent_token
from database import SessionLocal
from schemas.variables import (
    AgentVariablesRequest,
    AgentVariablesResponse,
    GlobalVariableCreateRequest,
    GlobalVariableDeleteRequest,
    GlobalVariableDeleteResponse,
    GlobalVariableHistoryResponse,
    GlobalVariableMutationResponse,
    GlobalVariableRevealResponse,
    GlobalVariablesResponse,
    GlobalVariableUpdateRequest,
)
from variables.service import (
    create_variable,
    delete_variable,
    list_variables,
    resolve_variables_for_execution,
    reveal_variable,
    update_variable,
    variable_history,
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


router = APIRouter(
    prefix="/variables",
    tags=["Variáveis globais"],
    dependencies=[Depends(get_usuario_atual)],
)


@router.get(
    "",
    response_model=GlobalVariablesResponse,
    summary="Listar variáveis globais",
    description=(
        "Lista as variáveis, seus valores e os Robots que as usam. Valor "
        "escondido vem como null. Requer 'Variables:view'."
    ),
    dependencies=[Depends(require_permission("Variables", "view"))],
)
def listar_variaveis(db: Session = Depends(get_db)):
    return {"status": "success", "variables": list_variables(db)}


@router.post(
    "",
    response_model=GlobalVariableMutationResponse,
    summary="Criar variável global",
    description=(
        "Cria uma variável com nome, valor, comentário e, se pedido, valor "
        "escondido (criptografado). Requer 'Variables:create'."
    ),
    dependencies=[Depends(require_permission("Variables", "create"))],
)
def criar_variavel(
    request: GlobalVariableCreateRequest,
    usuario=Depends(get_usuario_atual),
    db: Session = Depends(get_db),
):
    return {"status": "success", "variable": create_variable(db, request, user_id=usuario.id)}


@router.put(
    "/{variable_id}",
    response_model=GlobalVariableMutationResponse,
    summary="Alterar variável global",
    description=(
        "Altera valor, comentário e se o valor fica escondido. Sem valor, o "
        "gravado fica. O nome não muda. A próxima execução de cada Robot já "
        "recebe o valor novo. Requer 'Variables:edit'; mostrar de novo um "
        "valor escondido também exige 'Variables:reveal'."
    ),
    dependencies=[Depends(require_permission("Variables", "edit"))],
)
def alterar_variavel(
    variable_id: int,
    request: GlobalVariableUpdateRequest,
    usuario=Depends(get_usuario_atual),
    db: Session = Depends(get_db),
):
    can_reveal = usuario_tem_permissao(usuario, db, resource="Variables", action="reveal")
    return {
        "status": "success",
        "variable": update_variable(db, variable_id, request, user_id=usuario.id, can_reveal=can_reveal),
    }


@router.delete(
    "/{variable_id}",
    response_model=GlobalVariableDeleteResponse,
    summary="Excluir variável global",
    description=(
        "Exclui a variável depois de o operador digitar o nome. Robots que a "
        "declaram passam a falhar antes de iniciar. Requer 'Variables:delete'."
    ),
    dependencies=[Depends(require_permission("Variables", "delete"))],
)
def excluir_variavel(
    variable_id: int,
    request: GlobalVariableDeleteRequest,
    usuario=Depends(get_usuario_atual),
    db: Session = Depends(get_db),
):
    name = delete_variable(db, variable_id, confirm_name=request.confirm_name, user_id=usuario.id)
    return {"status": "success", "deleted_name": name}


@router.get(
    "/{variable_id}/history",
    response_model=GlobalVariableHistoryResponse,
    summary="Histórico da variável global",
    description=(
        "Criação, alterações, exclusões e revelações com valores anteriores. "
        "Valores de variável escondida vêm como null. Requer 'Variables:view'."
    ),
    dependencies=[Depends(require_permission("Variables", "view"))],
)
def historico_variavel(variable_id: int, db: Session = Depends(get_db)):
    return {"status": "success", "events": variable_history(db, variable_id)}


@router.post(
    "/{variable_id}/reveal",
    response_model=GlobalVariableRevealResponse,
    summary="Revelar valor escondido",
    description=(
        "Devolve o valor de uma variável escondida e registra no histórico "
        "quem viu. Requer 'Variables:reveal'."
    ),
    dependencies=[Depends(require_permission("Variables", "reveal"))],
)
def revelar_variavel(
    variable_id: int,
    usuario=Depends(get_usuario_atual),
    db: Session = Depends(get_db),
):
    return {"status": "success", **reveal_variable(db, variable_id, user_id=usuario.id)}


# ============================================================
# ROUTER - CHEETAH
# ============================================================
#
# Sem sessão de usuário: validar_agent_token autentica o Device.
# O serviço confere execução, Device, status e a lista declarada.
# ============================================================

variables_agent_router = APIRouter(
    prefix="/vault/agent",
    tags=["Variáveis globais - Device"],
)


@variables_agent_router.post(
    "/variables",
    response_model=AgentVariablesResponse,
    summary="Entregar variáveis globais a uma execução",
    description=(
        "Devolve ao Device os valores das variáveis que o código do Robot lê "
        "(lista gravada na publicação). A autenticação é feita pelo agent_token."
    ),
)
def entregar_variaveis_agent(
    request: AgentVariablesRequest,
    agent=Depends(validar_agent_token),
    db: Session = Depends(get_db),
):
    variables = resolve_variables_for_execution(db, agent, request.execution_id, request.names)
    return {"status": "success", "variables": variables}
