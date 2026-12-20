import { t } from "../i18n/index.ts";
// ============================================================
// SAVANNAZ CORE - AGENTS - TYPES
// ============================================================
//
// Contratos TypeScript utilizados pela área de Devices/Agents.
//
// Responsabilidade:
// - representar um Agent retornado pelo Control Room;
// - representar os dados locais utilizados no cadastro;
// - representar os ambientes operacionais suportados.
//
// Este módulo NÃO:
// - executa chamadas HTTP;
// - possui estado React;
// - renderiza componentes;
// - contém regras operacionais.
// ============================================================


// ============================================================
// AMBIENTE DO AGENT
// ============================================================
//
// Valores persistidos pelo backend.
//
// development:
//     Desenvolvimento / Homologação.
//
// production:
//     Produção.
// ============================================================

export type AgentEnvironment =
    | "development"
    | "production";


// ============================================================
// FUNÇÃO DO DEVICE
// ============================================================
//
// rpa:    executa só robôs (padrão).
// ai:     roda só as fontes dos Assistentes.
// rpa_ai: faz os dois.
// ============================================================

export type AgentWorkloadRole =
    | "rpa"
    | "ai"
    | "rpa_ai";

export const AGENT_WORKLOAD_ROLE_LABELS: Record<AgentWorkloadRole, string> = {
    rpa: "RPA",
    get ai() { return t("IA"); },
    get rpa_ai() { return t("RPA e IA"); },
};


// ============================================================
// IA DO DEVICE
// ============================================================
//
// sem_tela:      logon sem área de trabalho a cada pergunta (padrão).
// sessao_aberta: usa a sessão Windows aberta da conta de execução.
// ai_max_concurrent: "Perguntas ao mesmo tempo", de 1 a 32.
// ============================================================

export type AgentAiRunMode =
    | "sem_tela"
    | "sessao_aberta";

export const AGENT_AI_RUN_MODE_LABELS: Record<AgentAiRunMode, string> = {
    get sem_tela() { return t("Sem tela"); },
    get sessao_aberta() { return t("Sessão aberta"); },
};

export const AGENT_AI_MAX_CONCURRENT_MIN = 1;
export const AGENT_AI_MAX_CONCURRENT_MAX = 32;
export const AGENT_AI_MAX_CONCURRENT_DEFAULT = 4;


// ============================================================
// AGENT
// ============================================================
//
// Representa um Agent retornado pelo Control Room.
//
// Origem:
// GET /agents
// ============================================================

export interface Agent {
    agent_id: string;
    name: string;
    host: string;
    port: number;
    rpa_directory: string | null;
    status: string;
    accepting_work: boolean;
    maintenance_reason: string | null;
    availability_updated_at: string | null;
    // Opcional para tolerar Control Rooms anteriores a este campo.
    workload_role?: AgentWorkloadRole;
    // Opcionais para tolerar Control Rooms anteriores a estes campos.
    ai_run_mode?: AgentAiRunMode;
    ai_max_concurrent?: number;
    last_heartbeat: string | null;
    heartbeat_age_seconds: number | null;
    health_state: "healthy" | "stale" | "offline" | "never_seen";

    // Ambiente operacional administrado pelo Control Room.
    environment: AgentEnvironment;

    // Status atual da sessão Windows.
    session_status: string;

    // Usuário atualmente conectado na sessão Windows.
    username: string | null;

    // ID da Credencial de Dispositivo Windows associada para autenticar a
    // sessão de execução. null quando nenhuma credencial foi associada.
    // Opcional para tolerar Control Rooms anteriores a este campo.
    execution_credential_id?: number | null;


    // ========================================================
    // DISPLAY DESEJADO
    // ========================================================
    //
    // Configuração administrada pelo Control Room.
    // O Agent deverá aplicar essa configuração fisicamente
    // na sessão Windows.
    // ========================================================

    display_width: number;
    display_height: number;
    display_scale: number;


    // ========================================================
    // DISPLAY ATUAL
    // ========================================================
    //
    // Última resolução realmente detectada pelo RPA-Agent.
    // Pode ser null enquanto nenhum heartbeat com telemetria
    // de display tiver sido recebido.
    // ========================================================

    display_current: {
        width: number;
        height: number;
    } | null;


    // ========================================================
    // RESOLUÇÕES SUPORTADAS
    // ========================================================
    //
    // Capacidades reportadas pelo próprio Windows/driver
    // daquele Device.
    // ========================================================

    display_supported: Array<{
        width: number;
        height: number;
    }>;

}


export interface AgentMutationFailure {
    code: string;
    message: string;
    requestId?: string;
    retryable: boolean;
}

export type AgentProvisioningStage =
    | "creating"
    | "building"
    | "downloaded"
    | "waiting"
    | "connected"
    | "expired"
    | "failed"
    | "cancelled";

export interface AgentProvisioning {
    agent_id: string;
    name: string;
    environment: AgentEnvironment;
    status: "waiting" | "expired";
    created_at: string | null;
    expires_at: string | null;
}

export interface AgentProvisioningListResponse {
    status: "success";
    total: number;
    provisionings: AgentProvisioning[];
}

export type AgentCreateState =
    | { status: "idle" }
    | { status: "creating" }
    | { status: "building" | "downloaded" | "waiting" | "connected" | "expired" | "cancelled"; agentId: string }
    | { status: "failed"; failure: AgentMutationFailure; agentId?: string };
