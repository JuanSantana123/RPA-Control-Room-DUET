// ============================================================
// SAVANNAZ CORE - AGENTS - CARD
// ============================================================
//
// Card visual de um Device/Agent cadastrado.
//
// Responsabilidade:
// - apresentar identidade e status do Agent;
// - apresentar host, porta, usuário e diretório;
// - apresentar status da sessão Windows;
// - apresentar e permitir associar a Credencial Windows de execução;
// - disponibilizar ações de download e exclusão.
//
// As operações são recebidas através de callbacks.
//
// Este componente NÃO:
// - chama endpoints;
// - exclui Agents diretamente;
// - executa download diretamente;
// - altera estado global;
// - determina regras de disponibilidade.
// ============================================================

// Estado local utilizado pelo editor de configuração do display.
import {
    useState,
} from "react";


// Ícones utilizados visualmente pelo card do Device.
import {
    Activity,
    Bot,
    BrainCircuit,
    Clock3,
    Cpu,
    Download,
    FolderOpen,
    KeyRound,
    Monitor,
    Network,
    Settings2,
    Trash2,
    UserRound,
    Wrench,
} from "lucide-react";

import type {
    Agent,
    AgentEnvironment,
    AgentAiRunMode,
    AgentWorkloadRole,
} from "../../types/agents";
import type { DeviceOccupancyItem } from "../../types/baboonAssistants";
import {
    AGENT_AI_MAX_CONCURRENT_DEFAULT,
    AGENT_AI_MAX_CONCURRENT_MAX,
    AGENT_AI_MAX_CONCURRENT_MIN,
    AGENT_AI_RUN_MODE_LABELS,
    AGENT_WORKLOAD_ROLE_LABELS,
} from "../../types/agents";
import FeedbackBanner from "../ui/FeedbackBanner";
import PremiumSelect from "../ui/PremiumSelect";
import { Button } from "../ui/Button";
import { useInteraction } from "../../context/useInteraction";
import { Switch } from "../ui/Switch";
import { TextField } from "../ui/TextField";
import type { ExecutionCredentialOption } from "../../hooks/agents/useAgentsData";
import { intlLocale } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface AgentCardProps {
    agent: Agent;
    canEdit: boolean;
    canDelete: boolean;
    canBootstrap: boolean;
    // Agents:edit + DeviceCredentials:view.
    canAssignCredential: boolean;
    // DeviceCredentials:view: permite mostrar o nome da credencial.
    canViewCredentials: boolean;
    executionCredentials: ExecutionCredentialOption[];
    executionCredentialsLoading: boolean;
    executionCredentialsError: string;
    onReloadExecutionCredentials: () => void | Promise<void>;
    credentialBusy: boolean;
    onExecutionCredentialChange: (
        agentId: string,
        credentialId: number,
    ) => Promise<boolean>;
    onEnvironmentChange:
        (
            agentId: string,
            environment: AgentEnvironment
        ) => void | Promise<void>;


    onDisplayChange:
        (
            agentId: string,
            width: number,
            height: number,
            scale: number
        ) => void | Promise<void>;
    availabilityBusy: boolean;
    onAvailabilityChange: (
        agentId: string,
        acceptingWork: boolean,
        reason: string | null,
    ) => Promise<boolean>;
    workloadRoleBusy: boolean;
    onWorkloadRoleChange: (
        agentId: string,
        workloadRole: AgentWorkloadRole,
    ) => Promise<boolean>;
    aiSettingsBusy: boolean;
    // Ocupação de IA vinda do banco; ausente quando não carregada.
    occupancy?: DeviceOccupancyItem;
    onAiSettingsChange: (
        agentId: string,
        aiRunMode: AgentAiRunMode,
        aiMaxConcurrent: number,
    ) => Promise<boolean>;
    onDownload:
        (
            agentId: string
        ) => void | Promise<void>;

    onDelete:
        (
            agentId: string,
            agentName: string
        ) => void | Promise<void>;
}

const workloadRoleHints: Record<AgentWorkloadRole, string> = {
    rpa: "Executa robôs.",
    ai: "Roda só as fontes dos Agentes. Não executa robôs.",
    rpa_ai: "Executa robôs e as fontes dos Agentes.",
};

const workloadRoleOrder: AgentWorkloadRole[] = ["rpa", "ai", "rpa_ai"];

const aiRunModeHints: Record<AgentAiRunMode, string> = {
    sem_tela: "Entra com a conta de execução sem abrir a área de trabalho, a cada pergunta.",
    sessao_aberta: "Usa a sessão Windows da conta de execução, que precisa ficar aberta.",
};

const aiRunModeOrder: AgentAiRunMode[] = ["sem_tela", "sessao_aberta"];

function parseAiMaxConcurrent(value: string): number | null {
    if (!/^\d{1,2}$/.test(value.trim())) return null;
    const parsed = Number(value);
    return parsed >= AGENT_AI_MAX_CONCURRENT_MIN && parsed <= AGENT_AI_MAX_CONCURRENT_MAX
        ? parsed
        : null;
}

const healthLabels: Record<Agent["health_state"], string> = {
    healthy: "Saudável",
    stale: "Heartbeat atrasado",
    offline: "Offline",
    never_seen: "Aguardando heartbeat",
};

function formatHeartbeatAge(ageSeconds: number | null) {
    if (ageSeconds === null) return "Nunca recebido";
    if (ageSeconds < 10) return "Agora";
    if (ageSeconds < 60) return `Há ${ageSeconds} s`;
    if (ageSeconds < 3600) return `Há ${Math.floor(ageSeconds / 60)} min`;
    return `Há ${Math.floor(ageSeconds / 3600)} h`;
}


// ============================================================
// COMPONENTE
// ============================================================
function AgentCard({
    agent,
    canEdit,
    canDelete,
    canBootstrap,
    canAssignCredential,
    canViewCredentials,
    executionCredentials,
    executionCredentialsLoading,
    executionCredentialsError,
    onReloadExecutionCredentials,
    credentialBusy,
    onExecutionCredentialChange,
    onEnvironmentChange,
    onDisplayChange,
    availabilityBusy,
    onAvailabilityChange,
    workloadRoleBusy,
    onWorkloadRoleChange,
    aiSettingsBusy,
    occupancy,
    onAiSettingsChange,
    onDownload,
    onDelete,
}: AgentCardProps) {

    const { confirm } = useInteraction();

    const [editingAvailability, setEditingAvailability] = useState(false);
    const [editingCredential, setEditingCredential] = useState(false);
    const [selectedCredentialId, setSelectedCredentialId] = useState("");

    // ========================================================
    // FUNÇÃO DO DEVICE
    // ========================================================
    const workloadRole: AgentWorkloadRole = agent.workload_role ?? "rpa";
    const [editingWorkloadRole, setEditingWorkloadRole] = useState(false);
    const [selectedWorkloadRole, setSelectedWorkloadRole] = useState<AgentWorkloadRole>(workloadRole);

    // ========================================================
    // IA DO DEVICE (modo e perguntas ao mesmo tempo)
    // ========================================================
    const runsAi = workloadRole === "ai" || workloadRole === "rpa_ai";
    const aiRunMode: AgentAiRunMode = agent.ai_run_mode ?? "sem_tela";
    const aiMaxConcurrent = agent.ai_max_concurrent ?? AGENT_AI_MAX_CONCURRENT_DEFAULT;
    const [editingAiSettings, setEditingAiSettings] = useState(false);
    const [selectedAiRunMode, setSelectedAiRunMode] = useState<AgentAiRunMode>(aiRunMode);
    const [aiMaxConcurrentText, setAiMaxConcurrentText] = useState(String(aiMaxConcurrent));
    const parsedAiMaxConcurrent = parseAiMaxConcurrent(aiMaxConcurrentText);

    // ========================================================
    // CREDENCIAL WINDOWS DE EXECUÇÃO
    // ========================================================
    //
    // Sem credencial associada o Control Room não consegue abrir a
    // sessão Windows e recusa execuções Desktop neste Device.
    // ========================================================

    const associatedCredentialId = agent.execution_credential_id ?? null;
    const associatedCredential = associatedCredentialId === null
        ? undefined
        : executionCredentials.find((credential) => credential.id === associatedCredentialId);
    const credentialConfigured = associatedCredentialId !== null;
    const credentialLabel = !credentialConfigured
        ? "Não configurada"
        : associatedCredential
            ? associatedCredential.name
            : canViewCredentials && !executionCredentialsLoading && !executionCredentialsError
                ? "Credencial associada não encontrada"
                : "Configurada";
    const credentialHint = !credentialConfigured
        ? "Associe uma Credencial de Dispositivo Windows para executar robôs neste Device."
        : associatedCredential
            ? associatedCredential.identity
            : canViewCredentials && !executionCredentialsLoading && !executionCredentialsError
                ? "A credencial pode ter sido excluída. Associe outra credencial."
                : "Usada para abrir a sessão Windows das execuções.";

    const openCredentialEditor = () => {
        setSelectedCredentialId(
            associatedCredentialId !== null ? String(associatedCredentialId) : "",
        );
        setEditingCredential(true);
        void onReloadExecutionCredentials();
    };
    const [maintenanceReason, setMaintenanceReason] = useState("");
    // Nome amigável apresentado ao usuário.
    const environmentLabel =
        agent.environment === "production"
            ? "Produção"
            : "Desenvolvimento / Homologação";

    // ========================================================
    // CONFIGURAÇÃO LOCAL DO DISPLAY
    // ========================================================
    //
    // O editor permanece fechado por padrão.
    //
    // Os valores iniciais sempre refletem a configuração
    // desejada atualmente persistida no Control Room.
    // ========================================================

    const [
        editingDisplay,
        setEditingDisplay,
    ] = useState(false);


    const [
        selectedResolution,
        setSelectedResolution,
    ] = useState(
        `${agent.display_width}x${agent.display_height}`
    );


    const [
        selectedScale,
        setSelectedScale,
    ] = useState(
        agent.display_scale
    );


    // Resolução realmente detectada no último heartbeat.
    const currentResolution =
        agent.display_current
            ? (
                `${agent.display_current.width}x` +
                `${agent.display_current.height}`
            )
            : "Não informada";


    // Configuração desejada atualmente persistida.
    const configuredResolution =
        `${agent.display_width}x${agent.display_height}`;

    const heartbeatLabel = agent.last_heartbeat
        ? new Date(agent.last_heartbeat).toLocaleString(intlLocale())
        : "Ainda não recebido";
    const heartbeatAgeLabel = formatHeartbeatAge(agent.heartbeat_age_seconds);
    const healthLabel = healthLabels[agent.health_state];

    return (
        <article className={`agent-card${agent.accepting_work ? "" : " agent-card--maintenance"}${agent.health_state === "healthy" ? "" : " agent-card--attention"}`}>

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <div className="agent-card-header">

                <div className="agent-card-identity">

                    <div className="agent-avatar">

                        <Bot
                            size={20}
                            strokeWidth={1.7}
                        />

                    </div>


                    <div>

                        <h3>
                            {agent.name}
                        </h3>

                        <span className="agent-id">
                            {agent.agent_id}
                        </span>

                        <div
                            className={
                                agent.environment === "production"
                                    ? "agent-environment-badge agent-environment-production"
                                    : "agent-environment-badge agent-environment-development"
                            }
                        >
                            {environmentLabel}
                        </div>

                    </div>

                </div>


                <div
                    className={`agent-status agent-status-${agent.health_state}`}
                    title={agent.health_state === "healthy"
                        ? "Heartbeat dentro da janela operacional"
                        : "Verifique a conexão e o serviço do Agent"}
                >

                    <span className="status-dot"></span>

                    {healthLabel}

                </div>

            </div>

            <div className={`agent-availability${agent.accepting_work ? "" : " agent-availability--maintenance"}`}>
                {canEdit ? (
                <Switch
                    compact
                    checked={agent.accepting_work}
                    disabled={availabilityBusy}
                    label={agent.accepting_work ? "Novas reservas habilitadas" : "Device em manutenção"}
                    description={agent.accepting_work
                        ? agent.health_state === "healthy"
                            ? "O Device está apto para receber trabalho."
                            : "A fila aceita trabalho, mas o despacho aguarda a conexão normalizar."
                        : agent.maintenance_reason || "Novas reservas estão pausadas."}
                    onChange={async (event) => {
                        if (!event.target.checked) {
                            setMaintenanceReason("");
                            setEditingAvailability(true);
                            return;
                        }

                        const confirmed = await confirm({
                            title: "Liberar Device para novas execuções?",
                            description: `O Device "${agent.name}" voltará a aparecer nos seletores e poderá receber trabalho da fila.`,
                            confirmLabel: "Liberar Device",
                        });
                        if (confirmed) await onAvailabilityChange(agent.agent_id, true, null);
                    }}
                />
                ) : (
                    <div className="agent-availability-readonly">
                        <strong>{agent.accepting_work ? "Novas reservas habilitadas" : "Device em manutenção"}</strong>
                        <span>{agent.accepting_work
                            ? agent.health_state === "healthy"
                                ? "Apto para receber trabalho."
                                : "Aguardando a conexão normalizar."
                            : agent.maintenance_reason || "Novas reservas pausadas."}</span>
                    </div>
                )}
                {!agent.accepting_work && (
                    <span className="agent-maintenance-badge"><Wrench size={14} aria-hidden="true" /> Manutenção</span>
                )}
            </div>

            {canEdit && editingAvailability && agent.accepting_work && (
                <div className="agent-maintenance-editor">
                    <TextField
                        label="Motivo da manutenção"
                        value={maintenanceReason}
                        maxLength={240}
                        placeholder="Ex.: atualização do Windows ou validação do ambiente"
                        description="O motivo ficará visível para quem administra e agenda automações."
                        onChange={(event) => setMaintenanceReason(event.target.value)}
                    />
                    <div className="agent-maintenance-editor__actions">
                        <Button size="sm" variant="ghost" onClick={() => setEditingAvailability(false)}>Cancelar</Button>
                        <Button
                            size="sm"
                            variant="primary"
                            busy={availabilityBusy}
                            loadingLabel="Pausando Device"
                            disabled={!maintenanceReason.trim()}
                            onClick={async () => {
                                const updated = await onAvailabilityChange(
                                    agent.agent_id,
                                    false,
                                    maintenanceReason.trim(),
                                );
                                if (updated) setEditingAvailability(false);
                            }}
                        >
                            <Wrench size={14} aria-hidden="true" /> Pausar novas execuções
                        </Button>
                    </div>
                </div>
            )}


            {/* ==================================================
                FUNÇÃO DO DEVICE
                ================================================== */}

            <div className="agent-credential">
                <Cpu size={15} strokeWidth={1.8} aria-hidden="true" />
                <div className="agent-credential__text">
                    <span>Função</span>
                    <strong>{AGENT_WORKLOAD_ROLE_LABELS[workloadRole]}</strong>
                    <small>{workloadRoleHints[workloadRole]}</small>
                </div>
                {canEdit && !editingWorkloadRole && (
                    <Button
                        size="sm"
                        onClick={() => {
                            setSelectedWorkloadRole(workloadRole);
                            setEditingWorkloadRole(true);
                        }}
                    >
                        Alterar
                    </Button>
                )}
            </div>

            {canEdit && editingWorkloadRole && (
                <div className="agent-credential-editor">
                    <div className="agent-display-field">
                        <label htmlFor={`agent-workload-role-${agent.agent_id}`}>
                            Função do Device
                        </label>
                        <PremiumSelect
                            id={`agent-workload-role-${agent.agent_id}`}
                            value={selectedWorkloadRole}
                            disabled={workloadRoleBusy}
                            onChange={(event) => setSelectedWorkloadRole(event.target.value as AgentWorkloadRole)}
                        >
                            {workloadRoleOrder.map((role) => (
                                <option key={role} value={role}>
                                    {AGENT_WORKLOAD_ROLE_LABELS[role]}
                                </option>
                            ))}
                        </PremiumSelect>
                    </div>

                    {selectedWorkloadRole === "rpa_ai" && (
                        <FeedbackBanner
                            tone="warning"
                            title="Robô e chat na mesma máquina"
                            message="Um robô pesado pode deixar as respostas do chat lentas."
                        />
                    )}
                    {selectedWorkloadRole === "ai" && workloadRole !== "ai" && (
                        <FeedbackBanner
                            tone="info"
                            title="Este Device deixa de executar robôs"
                            message="Antes de salvar, ele não pode ter robô na fila, em execução ou agendamento ativo."
                        />
                    )}

                    <div className="agent-display-editor-actions">
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditingWorkloadRole(false)}
                        >
                            Cancelar
                        </Button>
                        <Button
                            size="sm"
                            variant="primary"
                            busy={workloadRoleBusy}
                            loadingLabel="Salvando Função"
                            disabled={selectedWorkloadRole === workloadRole}
                            onClick={async () => {
                                const updated = await onWorkloadRoleChange(
                                    agent.agent_id,
                                    selectedWorkloadRole,
                                );
                                if (updated) setEditingWorkloadRole(false);
                            }}
                        >
                            Salvar Função
                        </Button>
                    </div>
                </div>
            )}

            {/* ==================================================
                IA DO DEVICE
                ================================================== */}

            {runsAi && (
                <div className="agent-credential">
                    <BrainCircuit size={15} strokeWidth={1.8} aria-hidden="true" />
                    <div className="agent-credential__text">
                        <span>Fontes de IA</span>
                        <strong>
                            {AGENT_AI_RUN_MODE_LABELS[aiRunMode]} · {aiMaxConcurrent}{" "}
                            {aiMaxConcurrent === 1 ? "pergunta" : "perguntas"} ao mesmo tempo
                        </strong>
                        <small>{aiRunModeHints[aiRunMode]}</small>
                    </div>
                    {canEdit && !editingAiSettings && (
                        <Button
                            size="sm"
                            aria-label="Alterar IA do Device"
                            onClick={() => {
                                setSelectedAiRunMode(aiRunMode);
                                setAiMaxConcurrentText(String(aiMaxConcurrent));
                                setEditingAiSettings(true);
                            }}
                        >
                            Alterar
                        </Button>
                    )}
                </div>
            )}

            {runsAi && occupancy && (
                <div className="agent-credential agent-occupancy">
                    <Activity size={15} strokeWidth={1.8} aria-hidden="true" />
                    <div className="agent-credential__text">
                        <span>Ocupação de IA</span>
                        <strong>
                            {occupancy.running}/{occupancy.limit}{" "}
                            {occupancy.limit === 1 ? "pergunta rodando" : "perguntas rodando"}
                            {occupancy.waiting > 0 && ` · ${occupancy.waiting} esperando a vez`}
                        </strong>
                        <small>
                            {!occupancy.accepting_work
                                ? "Em manutenção: não recebe perguntas novas."
                                : occupancy.robot_name
                                    ? `Robô rodando agora: ${occupancy.robot_name}`
                                    : "Nenhum robô rodando agora."}
                        </small>
                    </div>
                </div>
            )}

            {runsAi && canEdit && editingAiSettings && (
                <div className="agent-credential-editor">
                    <div className="agent-display-field">
                        <label htmlFor={`agent-ai-run-mode-${agent.agent_id}`}>
                            Como rodar as fontes
                        </label>
                        <PremiumSelect
                            id={`agent-ai-run-mode-${agent.agent_id}`}
                            value={selectedAiRunMode}
                            disabled={aiSettingsBusy}
                            onChange={(event) => setSelectedAiRunMode(event.target.value as AgentAiRunMode)}
                        >
                            {aiRunModeOrder.map((mode) => (
                                <option key={mode} value={mode}>
                                    {AGENT_AI_RUN_MODE_LABELS[mode]}
                                </option>
                            ))}
                        </PremiumSelect>
                    </div>

                    {selectedAiRunMode === "sessao_aberta" && (
                        <FeedbackBanner
                            tone="warning"
                            title="A sessão Windows precisa ficar aberta"
                            message={
                                "A conta de execução fica conectada nesta máquina o tempo todo. "
                                + "Quem tiver acesso físico ou remoto a ela usa essa sessão. "
                                + "Bloqueie a tela e restrinja o acesso à máquina."
                            }
                        />
                    )}

                    <TextField
                        label="Perguntas ao mesmo tempo"
                        inputMode="numeric"
                        value={aiMaxConcurrentText}
                        maxLength={2}
                        disabled={aiSettingsBusy}
                        description={`De ${AGENT_AI_MAX_CONCURRENT_MIN} a ${AGENT_AI_MAX_CONCURRENT_MAX}. Cada pergunta usa memória da máquina; aumente aos poucos.`}
                        error={
                            parsedAiMaxConcurrent === null
                                ? `Informe um número de ${AGENT_AI_MAX_CONCURRENT_MIN} a ${AGENT_AI_MAX_CONCURRENT_MAX}.`
                                : undefined
                        }
                        onChange={(event) => setAiMaxConcurrentText(event.target.value)}
                    />

                    <div className="agent-display-editor-actions">
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditingAiSettings(false)}
                        >
                            Cancelar
                        </Button>
                        <Button
                            size="sm"
                            variant="primary"
                            busy={aiSettingsBusy}
                            loadingLabel="Salvando IA do Device"
                            disabled={
                                parsedAiMaxConcurrent === null
                                || (selectedAiRunMode === aiRunMode && parsedAiMaxConcurrent === aiMaxConcurrent)
                            }
                            onClick={async () => {
                                if (parsedAiMaxConcurrent === null) return;
                                const updated = await onAiSettingsChange(
                                    agent.agent_id,
                                    selectedAiRunMode,
                                    parsedAiMaxConcurrent,
                                );
                                if (updated) setEditingAiSettings(false);
                            }}
                        >
                            Salvar IA
                        </Button>
                    </div>
                </div>
            )}

            {/* ==================================================
                CREDENCIAL WINDOWS DE EXECUÇÃO
                ================================================== */}

            <div
                className={`agent-credential${credentialConfigured ? "" : " agent-credential--missing"}`}
            >
                <KeyRound size={15} strokeWidth={1.8} aria-hidden="true" />
                <div className="agent-credential__text">
                    <span>Credencial Windows de execução</span>
                    <strong>{credentialLabel}</strong>
                    <small>{credentialHint}</small>
                </div>
                {canAssignCredential && !editingCredential && (
                    <Button size="sm" onClick={openCredentialEditor}>
                        {credentialConfigured ? "Alterar" : "Associar"}
                    </Button>
                )}
            </div>

            {canAssignCredential && editingCredential && (
                <div className="agent-credential-editor">
                    {executionCredentialsError && (
                        <div className="agent-credential-editor__error" role="alert">
                            <span>{executionCredentialsError}</span>
                            <Button
                                size="sm"
                                variant="ghost"
                                busy={executionCredentialsLoading}
                                loadingLabel="Carregando"
                                onClick={() => { void onReloadExecutionCredentials(); }}
                            >
                                Tentar novamente
                            </Button>
                        </div>
                    )}

                    {!executionCredentialsLoading && !executionCredentialsError && executionCredentials.length === 0 ? (
                        <p className="agent-credential-editor__empty">
                            Nenhuma Credencial de Dispositivo cadastrada. Cadastre uma em
                            {" "}<strong>Credenciais &gt; Credenciais de Dispositivo</strong>{" "}
                            com o usuário e a senha do Windows deste Device.
                        </p>
                    ) : (
                        <div className="agent-display-field">
                            <label htmlFor={`agent-credential-${agent.agent_id}`}>
                                Credencial de Dispositivo
                            </label>
                            <PremiumSelect
                                id={`agent-credential-${agent.agent_id}`}
                                value={selectedCredentialId}
                                placeholder={executionCredentialsLoading ? "Carregando credenciais" : "Selecione a credencial"}
                                disabled={executionCredentialsLoading || credentialBusy}
                                onChange={(event) => setSelectedCredentialId(event.target.value)}
                            >
                                {executionCredentials.map((credential) => (
                                    <option key={credential.id} value={String(credential.id)}>
                                        {`${credential.name} (${credential.identity})`}
                                    </option>
                                ))}
                            </PremiumSelect>
                        </div>
                    )}

                    <div className="agent-display-editor-actions">
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditingCredential(false)}
                        >
                            Cancelar
                        </Button>
                        <Button
                            size="sm"
                            variant="primary"
                            busy={credentialBusy}
                            loadingLabel="Associando credencial"
                            disabled={
                                !selectedCredentialId
                                || selectedCredentialId === String(associatedCredentialId ?? "")
                                || executionCredentialsLoading
                            }
                            onClick={async () => {
                                const credentialId = Number(selectedCredentialId);
                                if (!Number.isInteger(credentialId) || credentialId <= 0) return;
                                const updated = await onExecutionCredentialChange(
                                    agent.agent_id,
                                    credentialId,
                                );
                                if (updated) setEditingCredential(false);
                            }}
                        >
                            Salvar credencial
                        </Button>
                    </div>
                </div>
            )}


            {/* ==================================================
                INFORMAÇÕES
                ================================================== */}

            <div className="agent-details">

                <div className="agent-detail">

                    <Monitor
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Host
                        </span>

                        <strong>
                            {agent.host || "-"}
                        </strong>

                    </div>

                </div>

                <div className="agent-detail">
                    <Clock3 size={15} strokeWidth={1.8} />
                    <div>
                        <span>Último heartbeat</span>
                        <strong title={heartbeatLabel}>{heartbeatAgeLabel}</strong>
                        <small>{heartbeatLabel}</small>
                    </div>
                </div>


                <div className="agent-detail">

                    <Network
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Porta
                        </span>

                        <strong>
                            {agent.port}
                        </strong>

                    </div>

                </div>


                <div className="agent-detail">

                    <UserRound
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Usuário da sessão
                        </span>

                        <strong>
                            {agent.username || "-"}
                        </strong>

                    </div>

                </div>


                <div className="agent-detail">

                    <FolderOpen
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Diretório dos robôs
                        </span>

                        <strong>
                            {agent.rpa_directory || "-"}
                        </strong>

                    </div>

                </div>


                {/* ==================================================
                    DISPLAY
                    ================================================== */}

                <div className="agent-detail">

                    <Monitor
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Resolução atual
                        </span>

                        <strong>
                            {currentResolution}
                        </strong>

                    </div>

                </div>


                <div className="agent-detail">

                    <Settings2
                        size={15}
                        strokeWidth={1.8}
                    />

                    <div>

                        <span>
                            Display configurado
                        </span>

                        <strong>
                            {configuredResolution}
                            {" · "}
                            {agent.display_scale}%
                        </strong>

                    </div>

                </div>

            </div>
            


            {/* ==================================================
                EDITOR DE DISPLAY
                ================================================== */}

            {canEdit && editingDisplay && (

                <div className="agent-display-editor">

                    <div className="agent-display-field">

                        <label htmlFor={`agent-resolution-${agent.agent_id}`}>
                            Resolução
                        </label>

                        <PremiumSelect
                            id={`agent-resolution-${agent.agent_id}`}
                            value={selectedResolution}
                            onChange={(event) => {
                                setSelectedResolution(
                                    event.target.value
                                );
                            }}
                        >

                            {agent.display_supported.map(
                                (resolution) => {

                                    const value =
                                        `${resolution.width}x${resolution.height}`;

                                    return (
                                        <option
                                            key={value}
                                            value={value}
                                        >
                                            {value}
                                        </option>
                                    );
                                }
                            )}

                        </PremiumSelect>

                    </div>


                    <div className="agent-display-field">

                        <label htmlFor={`agent-scale-${agent.agent_id}`}>
                            Escala
                        </label>

                        <PremiumSelect
                            id={`agent-scale-${agent.agent_id}`}
                            value={selectedScale}
                            onChange={(event) => {
                                setSelectedScale(
                                    Number(
                                        event.target.value
                                    )
                                );
                            }}
                        >
                            <option value={100}>
                                100%
                            </option>

                            <option value={125}>
                                125%
                            </option>

                            <option value={150}>
                                150%
                            </option>

                            <option value={175}>
                                175%
                            </option>

                            <option value={200}>
                                200%
                            </option>
                        </PremiumSelect>

                    </div>


                    <div className="agent-display-editor-actions">

                        <Button
                            size="sm"
                            onClick={() => {
                                setEditingDisplay(false);
                            }}
                        >
                            Cancelar
                        </Button>


                        <Button
                            size="sm"
                            variant="primary"
                            disabled={
                                !selectedResolution
                            }
                            onClick={async () => {

                                const [
                                    width,
                                    height,
                                ] =
                                    selectedResolution
                                        .split("x")
                                        .map(Number);

                                if (
                                    width === undefined ||
                                    height === undefined ||
                                    !Number.isFinite(width) ||
                                    !Number.isFinite(height)
                                ) {
                                    return;
                                }


                                await onDisplayChange(
                                    agent.agent_id,
                                    width,
                                    height,
                                    selectedScale
                                );


                                setEditingDisplay(false);
                            }}
                        >
                            Salvar display
                        </Button>

                    </div>

                </div>

            )}

            {/* ==================================================
                RODAPÉ / AÇÕES
                ================================================== */}

            <div className="agent-card-footer">

                <div className="agent-session">

                    Sessão:{" "}

                    <strong>
                        {agent.session_status || "unknown"}
                    </strong>

                </div>


                <div className="agent-actions">

                    {/* ==================================================
                        ALTERAR AMBIENTE
                        ==================================================
                        Ação independente.

                        IMPORTANTE:
                        este botão não pode ficar dentro do botão de
                        download, pois isso provoca propagação do clique
                        e dispara as duas ações.
                        ================================================== */}

                    {canEdit && (
                    <Button
                        size="sm"
                        onClick={async () => {

                            const novoAmbiente:
                                AgentEnvironment =
                                    agent.environment === "production"
                                        ? "development"
                                        : "production";

                            const confirmar = await confirm({
                                title:
                                    novoAmbiente === "production"
                                        ? "Mover Device para Produção?"
                                        : "Mover Device para Desenvolvimento?",
                                description:
                                    novoAmbiente === "production"
                                        ? `“${agent.name}” ficará disponível para execuções no ambiente de Produção.`
                                        : `“${agent.name}” deixará o ambiente de Produção e voltará para Desenvolvimento / Homologação.`,
                                confirmLabel: "Confirmar ambiente",
                                tone:
                                    novoAmbiente === "production"
                                        ? "danger"
                                        : "default",
                            });

                            if (!confirmar) {
                                return;
                            }

                            onEnvironmentChange(
                                agent.agent_id,
                                novoAmbiente
                            );
                        }}
                    >
                        Alterar ambiente
                    </Button>
                    )}
                    


                    {/* ==================================================
                        ALTERAR DISPLAY
                        ================================================== */}

                    {canEdit && (
                    <Button
                        size="sm"
                        onClick={() => {

                            // Sempre reabre o editor usando os valores
                            // atualmente persistidos no Control Room.
                            setSelectedResolution(
                                `${agent.display_width}x${agent.display_height}`
                            );

                            setSelectedScale(
                                agent.display_scale
                            );

                            setEditingDisplay(
                                (atual) => !atual
                            );
                        }}
                    >

                        <Settings2
                            size={15}
                            strokeWidth={1.8}
                        />

                        Alterar display

                    </Button>
                    )}

                    {/* ==================================================
                        DOWNLOAD
                        ================================================== */}

                    {canBootstrap && (
                    <Button
                        size="sm"
                        onClick={() => {
                            onDownload(
                                agent.agent_id
                            );
                        }}
                    >

                        <Download
                            size={15}
                            strokeWidth={1.8}
                        />

                        Baixar

                    </Button>
                    )}


                    {/* ==================================================
                        EXCLUSÃO
                        ================================================== */}

                    {canDelete && (
                    <Button
                        size="sm"
                        variant="danger"
                        onClick={() => {
                            onDelete(
                                agent.agent_id,
                                agent.name
                            );
                        }}
                    >

                        <Trash2
                            size={15}
                            strokeWidth={1.8}
                        />

                        Excluir

                    </Button>
                    )}

                </div>

            </div>

        </article>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default AgentCard;
