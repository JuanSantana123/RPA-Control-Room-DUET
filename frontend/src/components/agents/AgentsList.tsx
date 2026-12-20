// ============================================================
// SAVANNAZ CORE - AGENTS - LIST
// ============================================================
//
// Painel responsável pela apresentação da coleção de
// Devices/Agents cadastrados.
//
// Responsabilidade:
// - apresentar quantidade de Devices;
// - apresentar estado de carregamento;
// - apresentar estado vazio;
// - renderizar os AgentCards;
// - encaminhar ações de download e exclusão.
//
// Este componente NÃO:
// - carrega Agents;
// - executa chamadas HTTP;
// - modifica a coleção;
// - cadastra Devices;
// - controla mensagens globais de erro.
//
// A origem dos dados permanece em useAgentsData.ts.
// ============================================================

import {
    Monitor,
} from "lucide-react";

import AgentCard
    from "./AgentCard";
import type { ExecutionCredentialOption } from "../../hooks/agents/useAgentsData";

import { CardGridSkeleton }
    from "../ui/Skeletons";

import type {
    Agent,
    AgentAiRunMode,
    AgentWorkloadRole,
} from "../../types/agents";
import type { DeviceOccupancyItem } from "../../types/baboonAssistants";
import EmptyState from "../ui/EmptyState";
import AccessModeBadge from "../ui/AccessModeBadge";
import PanelHeader from "../ui/PanelHeader";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface AgentsListProps {
    agents: Agent[];
    loading: boolean;
    error: string;
    hasFilters: boolean;
    canCreate: boolean;
    canEdit: boolean;
    canDelete: boolean;
    canBootstrap: boolean;
    canAssignCredential: boolean;
    canViewCredentials: boolean;
    executionCredentials: ExecutionCredentialOption[];
    executionCredentialsLoading: boolean;
    executionCredentialsError: string;
    onReloadExecutionCredentials: () => void | Promise<void>;
    updatingCredential: string | null;
    onExecutionCredentialChange: (
        agentId: string,
        credentialId: number,
    ) => Promise<boolean>;
    onEnvironmentChange:
        (
            agentId: string,
            environment:
                "development" |
                "production"
        ) => void | Promise<void>;


    onDisplayChange:
        (
            agentId: string,
            width: number,
            height: number,
            scale: number
        ) => void | Promise<void>;
    updatingAvailability: string | null;
    onAvailabilityChange: (
        agentId: string,
        acceptingWork: boolean,
        reason: string | null,
    ) => Promise<boolean>;
    updatingWorkloadRole: string | null;
    onWorkloadRoleChange: (
        agentId: string,
        workloadRole: AgentWorkloadRole,
    ) => Promise<boolean>;
    updatingAiSettings: string | null;
    occupancyByAgent?: Record<string, DeviceOccupancyItem>;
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


// ============================================================
// COMPONENTE
// ============================================================

function AgentsList({
    agents,
    loading,
    error,
    hasFilters,
    canCreate,
    canEdit,
    canDelete,
    canBootstrap,
    canAssignCredential,
    canViewCredentials,
    executionCredentials,
    executionCredentialsLoading,
    executionCredentialsError,
    onReloadExecutionCredentials,
    updatingCredential,
    onExecutionCredentialChange,
    onEnvironmentChange,
    onDisplayChange,
    updatingAvailability,
    onAvailabilityChange,
    updatingWorkloadRole,
    onWorkloadRoleChange,
    updatingAiSettings,
    occupancyByAgent,
    onAiSettingsChange,
    onDownload,
    onDelete,
}: AgentsListProps) {

    return (
        <section className="content-panel agents-list-panel">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <PanelHeader
                icon={<Monitor />}
                title={t("Dispositivos cadastrados")}
                description={t("Dispositivos disponíveis para execução das automações.")}
                actions={(
                    <div className="panel-header-meta">
                        {!canCreate && !canEdit && !canDelete && !canBootstrap && <AccessModeBadge />}
                        <span className="panel-count">{agents.length}</span>
                        <span className="panel-count-label">{t("exibidos")}</span>
                    </div>
                )}
            />


            {/* ==================================================
                CARREGAMENTO
                ================================================== */}

            {loading && (
                <CardGridSkeleton count={3} />

            )}


            {/* ==================================================
                ESTADO VAZIO
                ================================================== */}

            {!loading &&
                !error &&
                agents.length === 0 && (

                    <EmptyState
                        icon={<Monitor />}
                        title={hasFilters ? t("Nenhum Device corresponde aos filtros") : t("Nenhum dispositivo cadastrado")}
                        description={hasFilters
                            ? t("Ajuste a pesquisa ou a disponibilidade para ampliar os resultados.")
                            : canCreate
                                ? t("Cadastre o primeiro dispositivo para começar a executar automações com segurança.")
                                : t("Nenhum dispositivo está disponível para consulta neste ambiente.")}
                    />

                )}


            {/* ==================================================
                GRID
                ================================================== */}

            {!loading &&
                agents.length > 0 && (

                    <div className="agents-grid">

                        {agents.map(
                            (agent) => (

                                <AgentCard
                                    key={
                                        agent.agent_id
                                    }
                                    agent={
                                        agent
                                    }
                                    canEdit={canEdit}
                                    canDelete={canDelete}
                                    canBootstrap={canBootstrap}
                                    canAssignCredential={canAssignCredential}
                                    canViewCredentials={canViewCredentials}
                                    executionCredentials={executionCredentials}
                                    executionCredentialsLoading={executionCredentialsLoading}
                                    executionCredentialsError={executionCredentialsError}
                                    onReloadExecutionCredentials={onReloadExecutionCredentials}
                                    credentialBusy={updatingCredential === agent.agent_id}
                                    onExecutionCredentialChange={onExecutionCredentialChange}

                                    onEnvironmentChange={
                                        onEnvironmentChange
                                    }
                                    onDisplayChange={
                                        onDisplayChange
                                    }
                                    availabilityBusy={updatingAvailability === agent.agent_id}
                                    onAvailabilityChange={onAvailabilityChange}
                                    workloadRoleBusy={updatingWorkloadRole === agent.agent_id}
                                    onWorkloadRoleChange={onWorkloadRoleChange}
                                    aiSettingsBusy={updatingAiSettings === agent.agent_id}
                                    occupancy={occupancyByAgent?.[agent.agent_id]}
                                    onAiSettingsChange={onAiSettingsChange}
                                    onDownload={
                                        onDownload
                                    }
                                    onDelete={
                                        onDelete
                                    }
                                />

                            )
                        )}

                    </div>

                )}

        </section>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default AgentsList;
