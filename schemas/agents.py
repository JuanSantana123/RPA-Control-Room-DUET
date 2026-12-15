# ============================================================
# SCHEMAS - AGENTS
# ============================================================
#
# Contratos HTTP utilizados pelas APIs de Agents.
#
# Este módulo contém somente validação/estrutura dos dados
# recebidos pela API. Não acessa banco nem executa regras
# de negócio.
# ============================================================

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AgentRegisterRequest(BaseModel):
    """
    Dados necessários para registrar/conectar um Agent
    previamente criado no Control Room.
    """

    agent_id: str = Field(
        ...,
        min_length=1,
        description="Identificador do Agent criado no Control Room.",
    )

    host: str = Field(
        ...,
        min_length=1,
        description="IP ou hostname utilizado para acessar o Agent.",
    )

    port: int = Field(
        ...,
        ge=1,
        le=65535,
        description="Porta HTTP utilizada pelo Agent.",
    )


class AgentCreateRequest(BaseModel):
    """
    Dados necessários para criar o cadastro inicial de um Agent.
    """
    # Ambiente operacional atribuído ao Agent.
    #
    # Literal impede que a API aceite valores arbitrários.
    # Somente os dois ambientes oficiais do SAVANNAZ são válidos.
    environment: Literal[
        "development",
        "production",
    ] = Field(
        default="development",
        description=(
            "Ambiente operacional do Agent: "
            "'development' ou 'production'."
        ),
    )
    port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="Porta HTTP utilizada pelo Agent na máquina.",
    )

    rpa_directory: str = Field(
        default=r"C:\ProgramData\Savannaz\Cheetah\robots",
        min_length=1,
        description=(
            "Diretório onde os pacotes dos RPAs serão "
            "armazenados na máquina do Agent."
        ),
    )


    # ========================================================
    # USUÁRIO WINDOWS DE EXECUÇÃO
    # ========================================================
    #
    # Identifica a conta Windows que deverá executar
    # automações Desktop neste Agent.
    #
    # Estes campos não armazenam senha.
    # A senha será tratada separadamente pelo Vault.
    #
    # Mantemos ambos opcionais nesta etapa para preservar
    # compatibilidade com fluxos existentes de criação.
    # ========================================================

    execution_username: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "Usuário Windows configurado para executar "
            "automações Desktop neste Agent."
        ),
    )

    execution_domain: str | None = Field(
        default=None,
        min_length=1,
        description=(
            "Domínio Windows ou nome da máquina associado "
            "ao usuário de execução."
        ),
    )


# ============================================================
# ============================================================
# ALTERAÇÃO DO USUÁRIO WINDOWS DE EXECUÇÃO
# ============================================================

class AgentExecutionUserUpdateRequest(BaseModel):
    """
    Configura a identidade Windows utilizada para executar
    automações Desktop em determinado Agent.

    A senha não faz parte deste contrato.
    A credencial será obtida posteriormente através do Vault.
    """

    execution_username: str = Field(
        ...,
        min_length=1,
        description=(
            "Usuário Windows que deverá executar "
            "automações Desktop."
        ),
    )

    execution_domain: str = Field(
        ...,
        min_length=1,
        description=(
            "Domínio Windows ou nome da máquina ao qual "
            "pertence o usuário de execução."
        ),
    )


# ============================================================
# ALTERAÇÃO DA CREDENCIAL WINDOWS DE EXECUÇÃO
# ============================================================

class AgentExecutionCredentialUpdateRequest(BaseModel):
    """
    Associa ao Agent uma Credencial de Dispositivo existente
    no Vault do SAVANNAZ.

    O Agent não recebe nem armazena senha nesta configuração.

    Apenas o identificador da credencial é persistido:

        execution_credential_id

    A validação de que a credencial pertence ao escopo
    "device" e ao tipo "windows" é responsabilidade da
    camada de serviço, não deste schema.
    """

    credential_id: int = Field(
        ...,
        gt=0,
        description=(
            "ID da Credencial de Dispositivo Windows que será "
            "utilizada para autenticar a sessão de execução."
        ),
    )

# ============================================================
# ALTERAÇÃO DE AMBIENTE DO AGENT
# ============================================================

class AgentEnvironmentUpdateRequest(BaseModel):
    """
    Dados permitidos para alteração administrativa do ambiente
    operacional de um Agent existente.
    """

    environment: Literal[
        "development",
        "production",
    ] = Field(
        ...,
        description=(
            "Novo ambiente operacional do Agent: "
            "'development' ou 'production'."
        ),
    )


# ============================================================
# ALTERAÇÃO DE DISPLAY DO AGENT
# ============================================================

class AgentDisplayUpdateRequest(BaseModel):
    """
    Configuração de display desejada para um Agent.

    O Control Room persiste a resolução escolhida pelo usuário.

    IMPORTANTE:
    A validação definitiva de suporte da resolução pertence
    ao próprio Agent, pois somente ele conhece os modos de
    vídeo disponibilizados pelo Windows/driver da máquina.
    """

    width: int = Field(
        ...,
        gt=0,
        description="Largura desejada da área de trabalho em pixels.",
    )

    height: int = Field(
        ...,
        gt=0,
        description="Altura desejada da área de trabalho em pixels.",
    )

    scale: int = Field(
        default=100,
        gt=0,
        description="Escala de exibição desejada em percentual.",
    )


class AgentWorkloadRoleUpdateRequest(BaseModel):
    """Nova Função do Device: rpa, ai ou rpa_ai."""

    workload_role: Literal["rpa", "ai", "rpa_ai"]


class AgentAiSettingsUpdateRequest(BaseModel):
    """Como o Device de IA roda as fontes e quantas ao mesmo tempo."""

    ai_run_mode: Literal["sem_tela", "sessao_aberta"]
    ai_max_concurrent: int = Field(ge=1, le=32, strict=True)


class AgentAvailabilityUpdateRequest(BaseModel):
    accepting_work: bool
    reason: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def validate_reason(self):
        normalized_reason = self.reason.strip() if self.reason else None
        if not self.accepting_work and not normalized_reason:
            raise ValueError("Informe o motivo da manutenção.")
        self.reason = None if self.accepting_work else normalized_reason
        return self


# ============================================================
# RESPOSTAS DO CATÁLOGO DE AGENTS
# ============================================================

class AgentDisplayMode(BaseModel):
    """Resolução reportada pelo Agent ou detectada no Windows."""

    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)


class AgentCatalogItem(BaseModel):
    """Representação segura de um Device na administração."""

    agent_id: str
    name: str
    environment: Literal["development", "production"]
    host: str | None
    port: int = Field(..., ge=1, le=65535)
    rpa_directory: str
    status: str
    accepting_work: bool
    maintenance_reason: str | None
    availability_updated_at: str | None
    workload_role: Literal["rpa", "ai", "rpa_ai"]
    ai_run_mode: Literal["sem_tela", "sessao_aberta"]
    ai_max_concurrent: int = Field(ge=1, le=32)
    last_heartbeat: str | None
    heartbeat_age_seconds: int | None = Field(default=None, ge=0)
    health_state: Literal["healthy", "stale", "offline", "never_seen"]
    session_status: str
    username: str | None
    execution_username: str | None
    execution_domain: str | None
    # Referência (somente o ID) da Credencial de Dispositivo Windows
    # associada para autenticar a sessão de execução. Nunca contém segredo.
    execution_credential_id: int | None = None
    display_width: int = Field(..., gt=0)
    display_height: int = Field(..., gt=0)
    display_scale: int = Field(..., gt=0)
    display_current: AgentDisplayMode | None
    display_supported: list[AgentDisplayMode]


class AgentExecutionItem(BaseModel):
    """Dados mínimos expostos ao seletor de execução manual."""

    agent_id: str
    name: str
    environment: Literal["development", "production"]
    host: str | None
    port: int = Field(..., ge=1, le=65535)
    status: str
    accepting_work: bool
    maintenance_reason: str | None
    workload_role: Literal["rpa", "ai", "rpa_ai"]
    ai_run_mode: Literal["sem_tela", "sessao_aberta"]
    ai_max_concurrent: int = Field(ge=1, le=32)
    session_status: str
    username: str | None
    execution_username: str | None
    execution_domain: str | None


class AgentCreatedItem(BaseModel):
    """Dados não sensíveis devolvidos após criar um Device."""

    agent_id: str
    name: str
    environment: Literal["development", "production"]
    port: int = Field(..., ge=1, le=65535)
    rpa_directory: str
    execution_username: str | None
    execution_domain: str | None
    status: str


class AgentProvisioningItem(BaseModel):
    """Estado público de uma identidade Cheetah ainda não conectada."""

    agent_id: str
    name: str
    environment: Literal["development", "production"]
    status: Literal["waiting", "expired"]
    created_at: str | None
    expires_at: str | None


class AgentProvisioningListResponse(BaseModel):
    status: Literal["success"]
    total: int = Field(..., ge=0)
    provisionings: list[AgentProvisioningItem]


class AgentListResponse(BaseModel):
    status: Literal["success"]
    total: int = Field(..., ge=0)
    agents: list[AgentCatalogItem]


class AgentExecutionListResponse(BaseModel):
    status: Literal["success"]
    total: int = Field(..., ge=0)
    agents: list[AgentExecutionItem]


class AgentErrorResponse(BaseModel):
    """Erro de domínio sem exposição de exceções ou segredos internos."""

    model_config = ConfigDict(extra="allow")

    status: Literal["error"]
    message: str
    error_code: str | None = None
    agent_id: str | None = None


class AgentDetailSuccessResponse(BaseModel):
    status: Literal["success"]
    agent: AgentCatalogItem


class AgentMutationSuccessResponse(AgentDetailSuccessResponse):
    message: str


class AgentCreateSuccessResponse(BaseModel):
    status: Literal["success"]
    message: str
    agent: AgentCreatedItem


class AgentDeleteSuccessResponse(BaseModel):
    status: Literal["success"]
    message: str
    agent_id: str


AgentDetailResponse = AgentDetailSuccessResponse | AgentErrorResponse
AgentMutationResponse = AgentMutationSuccessResponse | AgentErrorResponse
AgentCreateResponse = AgentCreateSuccessResponse | AgentErrorResponse
AgentDeleteResponse = AgentDeleteSuccessResponse | AgentErrorResponse
