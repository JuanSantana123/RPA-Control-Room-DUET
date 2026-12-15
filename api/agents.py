# ============================================================
# ROUTER - AGENTS
# ============================================================
#
# Camada HTTP do domínio de Agents.
#
# RESPONSABILIDADES DESTE ARQUIVO:
# - declarar URLs;
# - declarar métodos HTTP;
# - aplicar autenticação e RBAC;
# - receber parâmetros HTTP;
# - fornecer sessão de banco aos services;
# - delegar regras de negócio.
#
# REGRAS DE NEGÓCIO:
# agents/
#
# CONTRATOS:
# schemas/agents.py
# ============================================================

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from auth.dependencies import get_usuario_atual
from auth.permissions import require_permission
from database import SessionLocal
from schemas.agents import (
    AgentCreateRequest,
    AgentDisplayUpdateRequest,
    AgentEnvironmentUpdateRequest,
    AgentAvailabilityUpdateRequest,
    AgentWorkloadRoleUpdateRequest,
    AgentAiSettingsUpdateRequest,

    # Contrato utilizado para configurar o usuário Windows
    # responsável pelas automações Desktop deste Agent.
    AgentExecutionUserUpdateRequest,
    # Contrato utilizado para associar uma Credencial de
    # Dispositivo Windows ao Agent.
    AgentExecutionCredentialUpdateRequest,
    AgentRegisterRequest,
    AgentCreateResponse,
    AgentDeleteResponse,
    AgentDetailResponse,
    AgentExecutionListResponse,
    AgentListResponse,
    AgentMutationResponse,
    AgentProvisioningListResponse,
)
from schemas.agent_enrollment import (
    AgentEnrollmentRedeemRequest,
    AgentEnrollmentRedeemResponse,
)

from agents.bootstrap_service import (
    download_agent_bootstrap_service,
    obter_installation_config_service,
)

from agents.catalog_service import (
    alterar_ambiente_agent_service,
    alterar_disponibilidade_agent_service,
    alterar_funcao_agent_service,
    alterar_ia_agent_service,
    alterar_display_agent_service,

    # Configura a identidade Windows utilizada para
    # execução de automações Desktop neste Agent.
    alterar_usuario_execucao_agent_service,

    consultar_agent_service,
    cancelar_provisionamento_agent_service,
    criar_agent_service,
    excluir_agent_service,
    listar_agents_disponiveis_execucao_service,
    listar_agents_service,
    listar_agents_provisioning_service,
)

from agents.installer_service import (
    gerar_instalador_agent_service,
)
from agents.enrollment_service import (
    AgentEnrollmentError,
    PUBLIC_ENROLLMENT_ERROR,
    redeem_enrollment_grant,
)

from agents.monitoring_service import (
    monitorar_agents,
    verificar_agents_offline,
)

from agents.registration_service import (
    registrar_agent_service,
)
# ============================================================
# CREDENCIAL WINDOWS DE EXECUÇÃO
# ============================================================
#
# Regra de negócio responsável por validar e associar uma
# Credencial de Dispositivo Windows ao Agent.
# ============================================================

from agents.execution_credential_service import (
    associar_credencial_execucao_agent_service,
)

# ============================================================
# BANCO DE DADOS
# ============================================================

def get_db():
    """
    Cria uma sessão SQLAlchemy para a requisição HTTP.

    O FastAPI executa o bloco finally mesmo quando ocorre
    uma exceção durante o processamento da requisição.
    """

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# ============================================================
# ROUTER
# ============================================================

router = APIRouter(
    tags=["Agents"],
    dependencies=[
        Depends(get_usuario_atual),
    ],
)

# O próprio convite temporário autoriza somente a troca inicial. Este router
# não herda a sessão do navegador e não expõe nenhuma outra operação de Agent.
enrollment_router = APIRouter(tags=["Agent enrollment"])


@enrollment_router.post(
    "/agents/enrollment/redeem",
    response_model=AgentEnrollmentRedeemResponse,
    summary="Consumir convite de instalação do Cheetah",
)
def redeem_agent_enrollment(
    request: AgentEnrollmentRedeemRequest,
    db: Session = Depends(get_db),
):
    try:
        bootstrap = redeem_enrollment_grant(
            request.grant,
            request.port,
            db,
            tls_cert_sha256=request.tls_cert_sha256,
        )
        response = JSONResponse({"status": "success", "bootstrap": bootstrap})
    except AgentEnrollmentError:
        db.rollback()
        response = JSONResponse(
            status_code=401,
            content={
                "status": "error",
                "error_code": "invalid_enrollment_grant",
                "message": PUBLIC_ENROLLMENT_ERROR,
            },
        )

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


# ============================================================
# LISTAR AGENTS
# ============================================================

@router.get(
    "/agents",
    response_model=AgentListResponse,
    summary="Listar Devices",
    description=(
        "Retorna todos os Agents cadastrados no Control Room. "
        "A resposta contém informações de identificação, conexão, "
        "diretório de RPAs e status atual de cada Agent. "
        "Requer autenticação do usuário e a permissão 'Agents:view'."
    ),
    dependencies=[
        Depends(
            require_permission("Agents", "view")
        ),
    ],
)
def list_agents(
    db: Session = Depends(get_db),
):
    """
    Lista os Agents ativos cadastrados no Control Room.

    Permissão:
        Agents:view
    """

    return listar_agents_service(db)


# ============================================================
# LISTAR AGENTS DISPONÍVEIS PARA EXECUÇÃO
# ============================================================

@router.get(
    "/agents/execution/available-agents",
    response_model=AgentExecutionListResponse,
    summary="Listar Devices disponíveis para execução",
    description=(
        "Retorna os Agents cadastrados no Control Room que podem "
        "ser selecionados para uma execução manual de um robô. "
        "O endpoint é utilizado pelo frontend para apresentar "
        "os Agents disponíveis ao usuário. "
        "Não retorna o agent_token. "
        "Requer autenticação do usuário e a permissão "
        "'Executions:execute'."
    ),
    dependencies=[
        Depends(
            require_permission(
                "Executions",
                "execute",
            )
        ),
    ],
)
def listar_agents_disponiveis_para_execucao(
    db: Session = Depends(get_db),
):
    """
    Lista Agents disponíveis para execução manual.

    Permissão:
        Executions:execute
    """

    return listar_agents_disponiveis_execucao_service(
        db
    )


# ============================================================
# LISTAR PROVISIONAMENTOS PENDENTES
# ============================================================

@router.get(
    "/agents/provisioning",
    response_model=AgentProvisioningListResponse,
    operation_id="list_agent_provisionings",
    summary="Listar provisionamentos Cheetah pendentes",
    dependencies=[Depends(require_permission("Agents", "create"))],
)
def list_agent_provisionings(
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return listar_agents_provisioning_service(db)


# ============================================================
# CONSULTAR AGENT
# ============================================================

@router.get(
    "/agents/{agent_id}",
    response_model=AgentDetailResponse,
    summary="Consultar Device",
    description=(
        "Retorna os dados de um Agent específico cadastrado no "
        "Control Room. O Agent é localizado pelo seu identificador "
        "único (agent_id). "
        "Requer autenticação do usuário e a permissão 'Agents:view'."
    ),
    dependencies=[
        Depends(
            require_permission("Agents", "view")
        ),
    ],
)
def get_agent(
    agent_id: str,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Consulta um Agent pelo identificador.

    Permissão:
        Agents:view
    """

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return consultar_agent_service(
        agent_id,
        db,
    )


# ============================================================
# REGISTRAR AGENT
# ============================================================

@router.post(
    "/agents/register",
    summary="Registrar Device",
    description=(
        "Registra um Agent existente no Control Room. "
        "O endpoint valida a comunicação com o Agent informado, "
        "obtém suas informações de configuração e atualiza seu "
        "cadastro no Control Room. "
        "Requer autenticação do usuário e a permissão 'Agents:create'."
    ),
    dependencies=[
        Depends(
            require_permission("Agents", "create")
        ),
    ],
)
def register_agent(
    request: AgentRegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Valida e registra um Agent previamente criado.

    Permissão:
        Agents:create
    """

    return registrar_agent_service(
        request,
        db,
    )


# ============================================================
# CRIAR AGENT
# ============================================================

@router.post(
    "/agents",
    response_model=AgentCreateResponse,
    summary="Criar Device",
    description=(
        "Cria um novo Agent no Control Room. "
        "O Agent é criado inicialmente com status 'pending' "
        "e recebe um identificador e um token exclusivos. "
        "O token é utilizado posteriormente pelo Agent para "
        "autenticar suas comunicações com o Control Room. "
        "Requer autenticação do usuário e a permissão 'Agents:create'."
    ),
    dependencies=[
        Depends(
            require_permission("Agents", "create")
        ),
    ],
)
def create_agent(
    request: AgentCreateRequest,
    db: Session = Depends(get_db),
):
    """
    Cria o cadastro inicial de um Agent.

    Permissão:
        Agents:create
    """

    return criar_agent_service(
        request,
        db,
    )


# ============================================================
# CONFIGURAÇÃO DE INSTALAÇÃO
# ============================================================

@router.get(
    "/agents/{agent_id}/installation-config",
    summary="Obter configuração de instalação do Device",
    description=(
        "Retorna a configuração necessária para instalar e configurar "
        "um Agent específico. A resposta contém dados de bootstrap, "
        "incluindo o agent_token necessário para a comunicação do Agent "
        "com o Control Room. "
        "Este endpoint deve ser tratado como sensível e seu conteúdo "
        "não deve ser compartilhado. "
        "Requer autenticação do usuário e a permissão 'Agents:view'."
    ),
    dependencies=[
        Depends(
            # Este endpoint entrega configuração contendo material de
            # autenticação do Agent. Agents:view não é suficiente.
            require_permission("Agents", "bootstrap")
        ),
    ],
)
def get_installation_config(
    agent_id: str,
    db: Session = Depends(get_db),
):
    """
    Retorna a configuração de instalação do Agent.

    ATENÇÃO:
        O retorno contém agent_token.

    Permissão atual:
        Agents:view

    A adequação dessa permissão será analisada posteriormente
    durante o hardening de segurança.
    """

    return obter_installation_config_service(
        agent_id,
        db,
    )


# ============================================================
# DOWNLOAD DO BOOTSTRAP
# ============================================================

@router.get(
    "/agents/{agent_id}/bootstrap",
    summary="Baixar bootstrap do Device",
    description=(
        "Gera e retorna o arquivo de bootstrap necessário para "
        "configurar um Agent específico. O arquivo contém as "
        "informações necessárias para o Agent se conectar ao "
        "Control Room, incluindo o agent_token. "
        "Este arquivo deve ser tratado como uma credencial sensível. "
        "Requer autenticação do usuário e a permissão 'Agents:view'."
    ),
    dependencies=[
        Depends(
            # O arquivo de bootstrap contém agent_token e, portanto,
            # exige autorização específica para material de bootstrap.
            require_permission("Agents", "bootstrap")
        ),
    ],
)
def download_agent_bootstrap(
    agent_id: str,
    db: Session = Depends(get_db),
):
    """
    Gera o bootstrap para download.

    ATENÇÃO:
        O arquivo contém agent_token.

    Permissão atual:
        Agents:view
    """

    return download_agent_bootstrap_service(
        agent_id,
        db,
    )


# ============================================================
# DOWNLOAD DO INSTALADOR
# ============================================================

@router.post(
    "/agents/{agent_id}/download",
    summary="Baixar instalador do Device",
    description=(
        "Gera e disponibiliza o instalador personalizado de um Agent. "
        "O instalador é configurado com as informações necessárias "
        "para que o Agent se conecte ao Control Room. "
        "O instalador recebe somente um convite temporário, de uso único. "
        "O agent_token permanente é entregue diretamente ao Cheetah durante o vínculo "
        "e não faz parte do arquivo baixado. "
        "Requer autenticação do usuário e a permissão 'Agents:create'."
    ),
    dependencies=[
        Depends(
            # O instalador é personalizado com material de autenticação
            # do Agent, portanto sua obtenção exige Agents:bootstrap.
            require_permission("Agents", "bootstrap")
        ),
    ],
)
def download_agent(
    agent_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Gera o instalador personalizado do Agent.

    Permissão:
        Agents:create
    """

    return gerar_instalador_agent_service(
        agent_id,
        db,
        request_url=str(request.url),
    )

# ============================================================
# ALTERAR AMBIENTE DO AGENT
# ============================================================

@router.patch(
    "/agents/{agent_id}/environment",
    response_model=AgentMutationResponse,
    summary="Alterar ambiente do Device",
    description=(
        "Altera administrativamente o ambiente operacional "
        "de um Agent entre Desenvolvimento/Homologação e Produção. "
        "Requer a permissão 'Agents:edit'."
    ),
    dependencies=[
        Depends(
            require_permission(
                "Agents",
                "edit",
            )
        ),
    ],
)
def update_agent_environment(
    agent_id: str,
    request: AgentEnvironmentUpdateRequest,
    db: Session = Depends(get_db),
):
    """
    Altera o ambiente operacional do Device.

    Permissão:
        Agents:edit
    """

    return alterar_ambiente_agent_service(
        agent_id,
        request.environment,
        db,
    )

# ============================================================
# ALTERAR DISPLAY DO AGENT
# ============================================================

@router.patch(
    "/agents/{agent_id}/display",
    response_model=AgentMutationResponse,
    summary="Alterar configuração de display do Device",
    description=(
        "Altera a resolução e a escala desejadas para a "
        "sessão Windows do Agent. "
        "Requer a permissão 'Agents:edit'."
    ),
    dependencies=[
        Depends(
            require_permission(
                "Agents",
                "edit",
            )
        ),
    ],
)
def update_agent_display(
    agent_id: str,
    request: AgentDisplayUpdateRequest,
    db: Session = Depends(get_db),
):
    """
    Persiste a configuração de display desejada.

    A aplicação física dessa configuração será realizada
    posteriormente pelo próprio RPA-Agent.

    Permissão:
        Agents:edit
    """

    return alterar_display_agent_service(
        agent_id=agent_id,
        width=request.width,
        height=request.height,
        scale=request.scale,
        db=db,
    )



# ============================================================
# ALTERAR USUÁRIO WINDOWS DE EXECUÇÃO
# ============================================================

@router.patch(
    "/agents/{agent_id}/execution-user",
    response_model=AgentMutationResponse,
    summary="Alterar usuário Windows de execução do Device",
    description=(
        "Configura a identidade Windows que deverá executar "
        "automações Desktop neste Agent. "
        "Este endpoint armazena somente usuário e domínio. "
        "Nenhuma senha é recebida ou persistida aqui. "
        "Requer a permissão 'Agents:edit'."
    ),
    dependencies=[
        Depends(
            require_permission(
                "Agents",
                "edit",
            )
        ),
    ],
)
def update_agent_execution_user(
    agent_id: str,
    request: AgentExecutionUserUpdateRequest,
    db: Session = Depends(get_db),
):
    """
    Configura o usuário Windows de execução Desktop do Agent.

    A identidade é composta por:

        execution_domain\\execution_username

    Exemplo:

        RPA\\savannaz_rpa

    A senha não pertence a este endpoint.
    O material de autenticação será tratado posteriormente
    através do Vault do SAVANNAZ.

    Permissão:
        Agents:edit
    """

    return alterar_usuario_execucao_agent_service(
        agent_id=agent_id,
        execution_username=request.execution_username,
        execution_domain=request.execution_domain,
        db=db,
    )



# ============================================================
# ALTERAR CREDENCIAL WINDOWS DE EXECUÇÃO
# ============================================================

@router.patch(
    "/agents/{agent_id}/execution-credential",
    summary="Associar credencial Windows de execução ao Device",
    description=(
        "Associa uma Credencial de Dispositivo Windows existente "
        "no Vault ao Agent. "
        "Nenhuma senha é recebida ou retornada por este endpoint. "
        "Requer a permissão 'Agents:edit'."
    ),
    dependencies=[
        Depends(
            require_permission(
                "Agents",
                "edit",
            )
        ),
    ],
)
def update_agent_execution_credential(
    agent_id: str,
    request: AgentExecutionCredentialUpdateRequest,
    db: Session = Depends(get_db),
):
    """
    Associa ao Agent a credencial Windows que será utilizada
    posteriormente no fluxo de autenticação da sessão.

    A API recebe somente:

        credential_id

    A validação de:

        scope == "device"
        credential_type == "windows"

    pertence ao execution_credential_service.

    Nenhum segredo é acessado nesta camada HTTP.
    """

    return associar_credencial_execucao_agent_service(
        agent_id=agent_id,
        credential_id=request.credential_id,
        db=db,
    )
# ============================================================
# CANCELAR PROVISIONAMENTO PENDENTE
# ============================================================

@router.delete(
    "/agents/{agent_id}/provisioning",
    response_model=AgentDeleteResponse,
    summary="Cancelar provisionamento Cheetah pendente",
    dependencies=[
        Depends(require_permission("Agents", "create")),
        Depends(require_permission("Agents", "bootstrap")),
    ],
)
def cancel_agent_provisioning(
    agent_id: str,
    db: Session = Depends(get_db),
):
    result = cancelar_provisionamento_agent_service(agent_id, db)
    if result.get("status") == "success":
        return result

    status_code = {
        "agent_already_connected": 409,
        "agent_provisioning_not_found": 404,
    }.get(result.get("error_code"), 500)
    return JSONResponse(status_code=status_code, content=result)


# ============================================================
# EXCLUIR AGENT
# ============================================================

@router.delete(
    "/agents/{agent_id}",
    response_model=AgentDeleteResponse,
    summary="Excluir Device",
    description=(
        "Remove logicamente um Agent cadastrado no Control Room. "
        "O registro permanece no banco para preservar o histórico "
        "das execuções relacionadas. "
        "Requer autenticação do usuário e a permissão 'Agents:delete'."
    ),
    dependencies=[
        Depends(
            require_permission("Agents", "delete")
        ),
    ],
)
def delete_agent(
    agent_id: str,
    db: Session = Depends(get_db),
):
    """
    Executa o soft delete do Agent.

    Permissão:
        Agents:delete
    """

    return excluir_agent_service(
        agent_id,
        db,
    )


@router.patch(
    "/agents/{agent_id}/availability",
    response_model=AgentMutationResponse,
    summary="Alterar disponibilidade operacional do Device",
    description=(
        "Pausa ou retoma novas reservas sem interromper uma execução em andamento. "
        "Requer a permissão 'Agents:edit'."
    ),
    dependencies=[Depends(require_permission("Agents", "edit"))],
)
def update_agent_availability(
    agent_id: str,
    request: AgentAvailabilityUpdateRequest,
    db: Session = Depends(get_db),
):
    return alterar_disponibilidade_agent_service(
        agent_id=agent_id,
        accepting_work=request.accepting_work,
        reason=request.reason,
        db=db,
    )


@router.patch(
    "/agents/{agent_id}/workload-role",
    response_model=AgentMutationResponse,
    summary="Alterar a Função do Device",
    description=(
        "Define se o Device executa robôs (rpa), fontes dos Assistentes (ai) "
        "ou os dois (rpa_ai). Requer a permissão 'Agents:edit'."
    ),
    dependencies=[Depends(require_permission("Agents", "edit"))],
)
def update_agent_workload_role(
    agent_id: str,
    request: AgentWorkloadRoleUpdateRequest,
    db: Session = Depends(get_db),
):
    return alterar_funcao_agent_service(
        agent_id=agent_id,
        workload_role=request.workload_role,
        db=db,
    )


@router.patch(
    "/agents/{agent_id}/ai-settings",
    response_model=AgentMutationResponse,
    summary="Alterar como o Device roda as fontes de IA",
    description=(
        "Define o modo (sem_tela ou sessao_aberta) e quantas fontes dos "
        "Assistentes o Device roda ao mesmo tempo (1 a 32). Requer a "
        "permissão 'Agents:edit'."
    ),
    dependencies=[Depends(require_permission("Agents", "edit"))],
)
def update_agent_ai_settings(
    agent_id: str,
    request: AgentAiSettingsUpdateRequest,
    db: Session = Depends(get_db),
):
    return alterar_ia_agent_service(
        agent_id=agent_id,
        ai_run_mode=request.ai_run_mode,
        ai_max_concurrent=request.ai_max_concurrent,
        db=db,
    )
