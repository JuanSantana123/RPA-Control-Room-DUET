// ============================================================

import { useMemo, useState } from "react";
import { MonitorCheck, RefreshCw, TriangleAlert, Wrench } from "lucide-react";
// SAVANNAZ CORE - AGENTS PAGE
// ============================================================
//
// Página principal da área de Devices/Agents.
//
// Responsabilidade:
// - compor a interface da feature;
// - conectar os dados aos componentes visuais;
// - encaminhar as operações fornecidas pelo hook;
// - apresentar mensagens globais de erro.
//
// A lógica operacional foi distribuída para:
//
// useAgentsData
// - carregamento dos Agents;
// - cadastro;
// - exclusão;
// - download;
// - estado do formulário;
// - loading e erros.
//
// Componentes:
// - AgentsHeader;
// - AgentCreatePanel;
// - AgentsList;
// - AgentCard.
//
// Esta página NÃO deve concentrar:
// - chamadas HTTP;
// - implementação de cards;
// - implementação do formulário;
// - regras de cadastro;
// - manipulação do download;
// - regras de exclusão.
//
// Dessa forma, Agents.tsx permanece como camada de
// composição/orquestração da feature.
// ============================================================

import AgentsHeader
    from "../components/agents/AgentsHeader";

import AgentCreatePanel
    from "../components/agents/AgentCreatePanel";

import AgentProvisioningDialog
    from "../components/agents/AgentProvisioningDialog";

import AgentProvisioningTray
    from "../components/agents/AgentProvisioningTray";

import AgentsList
    from "../components/agents/AgentsList";

import {
    useAgentsData,
} from "../hooks/agents/useAgentsData";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import SearchField from "../components/ui/SearchField";
import PremiumSelect from "../components/ui/PremiumSelect";
import { IconButton } from "../components/ui/Button";
import { useAuth } from "../context/useAuth";
import { useDeviceOccupancy } from "../hooks/agents/useDeviceOccupancy";
import { intlLocale } from "../i18n/index.ts";
import { t } from "../i18n/index.ts";


// ============================================================
// PÁGINA DE AGENTS
// ============================================================

function Agents() {

    const { can } = useAuth();
    const canCreateAgents = can("Agents:create");
    const canEditAgents = can("Agents:edit");
    const canDeleteAgents = can("Agents:delete");
    const canBootstrapAgents = can("Agents:bootstrap");
    // Ocupação de IA: leitura separada do catálogo, com erro próprio.
    const occupancy = useDeviceOccupancy(can("Agents:view"));
    // Associar a credencial Windows exige editar o Device e consultar as
    // Credenciais de Dispositivo; o backend continua sendo a autoridade.
    const canViewDeviceCredentials = can("DeviceCredentials:view");
    const canAssignExecutionCredential = canEditAgents && canViewDeviceCredentials;

    // ========================================================
    // DADOS / OPERAÇÕES
    // ========================================================
    //
    // Toda a responsabilidade operacional da feature fica
    // encapsulada no hook.
    //
    // A página apenas distribui estado e callbacks para os
    // componentes responsáveis pela apresentação.
    // ========================================================

    const {
        agents,
        provisionings,
        selectedProvisioningId,
        loading,
        error,
        errorKind,
        clearError,

        creatingAgent,
        createState,
        updatingAvailability,
        updatingWorkloadRole,
        updatingAiSettings,
        refreshing,
        lastUpdated,

        cadastrarAgent,
        redownloadProvisioning,
        selectProvisioning,
        cancelProvisioning,
        alterarAmbienteAgent,
        alterarDisponibilidadeAgent,
        alterarFuncaoAgent,
        alterarIaAgent,
        alterarDisplayAgent,
        excluirAgent,
        baixarAgent,
        carregarAgents,
        updatingCredential,
        executionCredentials,
        executionCredentialsLoading,
        executionCredentialsError,
        carregarCredenciaisExecucao,
        alterarCredencialExecucaoAgent,
    } = useAgentsData({
        provisioningEnabled: canCreateAgents && canBootstrapAgents,
        executionCredentialsEnabled: canViewDeviceCredentials,
    });

    const [search, setSearch] = useState("");
    const [availabilityFilter, setAvailabilityFilter] = useState("all");
    const [provisioningDialogOpen, setProvisioningDialogOpen] = useState(false);

    const selectedProvisioning = provisionings.find(
        (item) => item.agent_id === selectedProvisioningId,
    );

    const prepareAgent = async () => {
        setProvisioningDialogOpen(true);
        await cadastrarAgent();
    };

    const openProvisioning = (agentId: string) => {
        selectProvisioning(agentId);
        setProvisioningDialogOpen(true);
    };

    const retryProvisioning = async (agentId?: string) => {
        setProvisioningDialogOpen(true);
        if (agentId) await redownloadProvisioning(agentId);
        else await cadastrarAgent();
    };

    const cancelPendingProvisioning = async (agentId: string) => {
        const cancelled = await cancelProvisioning(agentId);
        if (cancelled) setProvisioningDialogOpen(false);
    };

    const filteredAgents = useMemo(() => {
        const normalizedSearch = search.trim().toLocaleLowerCase("pt-BR");
        return agents.filter((agent) => {
            const matchesSearch = !normalizedSearch || [agent.name, agent.agent_id, agent.host]
                .some((value) => value?.toLocaleLowerCase("pt-BR").includes(normalizedSearch));
            const matchesAvailability = availabilityFilter === "all"
                || (availabilityFilter === "available" && agent.accepting_work && agent.health_state === "healthy")
                || (availabilityFilter === "maintenance" && !agent.accepting_work)
                || (availabilityFilter === "attention" && agent.health_state !== "healthy");
            return matchesSearch && matchesAvailability;
        });
    }, [agents, availabilityFilter, search]);

    const availableCount = agents.filter(
        (agent) => agent.accepting_work && agent.health_state === "healthy"
    ).length;
    const maintenanceCount = agents.filter((agent) => !agent.accepting_work).length;
    const attentionCount = agents.filter((agent) => agent.health_state !== "healthy").length;
    const syncStatusLabel = lastUpdated
        ? t("Atualizado às {hora}", { hora: lastUpdated.toLocaleTimeString(intlLocale(), { hour: "2-digit", minute: "2-digit", second: "2-digit" }) })
        : t("Aguardando primeira leitura");


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div className="page-container agents-page">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <AgentsHeader />


            {/* ==================================================
                MENSAGEM DE ERRO
                ================================================== */}

            {error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Não foi possível concluir a operação")}
                    message={error}
                    hint={errorKind === "create"
                        ? t("O formulário foi preservado. A mensagem permanecerá visível até você fechar ou repetir o cadastro.")
                        : agents.length > 0
                            ? t("O último estado válido permanece visível enquanto você tenta novamente.")
                            : t("Verifique a conexão com o Control Room e tente novamente.")}
                    action={errorKind === "create" && createState.status === "failed" && createState.failure.retryable ? {
                        label: createState.agentId ? t("Tentar download novamente") : t("Repetir cadastro"),
                        onClick: () => retryProvisioning(createState.agentId),
                        busy: creatingAgent,
                    } : errorKind === "catalog" ? {
                        label: t("Atualizar catálogo"),
                        onClick: carregarAgents,
                        busy: refreshing,
                    } : undefined}
                    onDismiss={clearError}
                />
            )}


            {/* ==================================================
                CADASTRO
                ================================================== */}

            {canCreateAgents && canBootstrapAgents && <AgentCreatePanel
                creatingAgent={
                    creatingAgent
                }
                createState={createState}
                onCreate={
                    prepareAgent
                }
            />}

            {canCreateAgents && canBootstrapAgents && (
                <AgentProvisioningTray
                    provisionings={provisionings}
                    selectedId={selectedProvisioningId}
                    onOpen={openProvisioning}
                    onRedownload={retryProvisioning}
                    onCancel={cancelPendingProvisioning}
                />
            )}

            <section className="agents-operations" aria-labelledby="agents-operations-title">
                <div className="agents-operations__summary">
                    <div>
                        <span>{t("Capacidade disponível")}</span>
                        <strong>{availableCount}</strong>
                        <small>{t("online e aceitando trabalho")}</small>
                    </div>
                    <div>
                        <span>{t("Em manutenção")}</span>
                        <strong>{maintenanceCount}</strong>
                        <small>{t("reservas pausadas conscientemente")}</small>
                    </div>
                    <div>
                        <span>{t("Requer atenção")}</span>
                        <strong>{attentionCount}</strong>
                        <small>{t("heartbeat atrasado, ausente ou offline")}</small>
                    </div>
                </div>
                <div className="agents-operations__toolbar">
                    <div>
                        <h2 id="agents-operations-title">{t("Visão operacional dos Devices")}</h2>
                        <p>{t("Encontre rapidamente a máquina adequada e controle novas reservas.")}</p>
                    </div>
                    <SearchField
                        label={t("Pesquisar Devices")}
                        value={search}
                        placeholder={t("Pesquisar por nome, ID ou host…")}
                        onValueChange={setSearch}
                    />
                    <div className="agents-availability-filter">
                        <label htmlFor="agents-availability-filter">{t("Disponibilidade")}</label>
                        <PremiumSelect
                            id="agents-availability-filter"
                            value={availabilityFilter}
                            onChange={(event) => setAvailabilityFilter(event.target.value)}
                        >
                            <option value="all">{t("Todos os Devices")}</option>
                            <option value="available">{t("Disponíveis")}</option>
                            <option value="maintenance">{t("Em manutenção")}</option>
                            <option value="attention">{t("Requer atenção")}</option>
                        </PremiumSelect>
                    </div>
                    <div className="agents-operations__legend" aria-label={t("Legenda operacional")}>
                        <span><MonitorCheck size={14} /> {t("Disponível")}</span>
                        <span><Wrench size={14} /> {t("Manutenção")}</span>
                        <span><TriangleAlert size={14} /> {t("Atenção")}</span>
                        <span className="agents-refresh-status" aria-live="polite">
                            {refreshing ? t("Atualizando…") : syncStatusLabel}
                        </span>
                        <IconButton
                            size="sm"
                            label={t("Atualizar Devices agora")}
                            tooltip={t("Atualizar saúde dos Devices")}
                            busy={refreshing}
                            icon={<RefreshCw size={15} aria-hidden="true" />}
                            onClick={carregarAgents}
                        />
                    </div>
                </div>
            </section>


            {occupancy.error && (
                <FeedbackBanner
                    tone="warning"
                    title={t("Ocupação de IA desatualizada")}
                    message={occupancy.error}
                    hint={t("A última ocupação válida continua nos cartões.")}
                    action={{ label: t("Tentar de novo"), onClick: occupancy.reload }}
                />
            )}

            {/* ==================================================
                LISTAGEM
                ================================================== */}

            <AgentsList
                agents={
                    filteredAgents
                }
                loading={
                    loading
                }
                error={
                    error
                }
                hasFilters={Boolean(search.trim()) || availabilityFilter !== "all"}
                canCreate={canCreateAgents}
                canEdit={canEditAgents}
                canDelete={canDeleteAgents}
                canBootstrap={canBootstrapAgents}
                canAssignCredential={canAssignExecutionCredential}
                canViewCredentials={canViewDeviceCredentials}
                executionCredentials={executionCredentials}
                executionCredentialsLoading={executionCredentialsLoading}
                executionCredentialsError={executionCredentialsError}
                onReloadExecutionCredentials={carregarCredenciaisExecucao}
                updatingCredential={updatingCredential}
                onExecutionCredentialChange={alterarCredencialExecucaoAgent}
                onEnvironmentChange={
                    alterarAmbienteAgent
                }
                onDisplayChange={
                    alterarDisplayAgent
                }
                updatingAvailability={updatingAvailability}
                onAvailabilityChange={alterarDisponibilidadeAgent}
                updatingWorkloadRole={updatingWorkloadRole}
                onWorkloadRoleChange={alterarFuncaoAgent}
                updatingAiSettings={updatingAiSettings}
                occupancyByAgent={occupancy.byAgent}
                onAiSettingsChange={alterarIaAgent}
                onDownload={
                    baixarAgent
                }


                onDelete={
                    excluirAgent
                }
            />

            {canCreateAgents && canBootstrapAgents && (
                <AgentProvisioningDialog
                    open={provisioningDialogOpen}
                    state={createState}
                    provisioning={selectedProvisioning}
                    onClose={() => setProvisioningDialogOpen(false)}
                    onRetry={retryProvisioning}
                    onCancel={cancelPendingProvisioning}
                    onComplete={() => setProvisioningDialogOpen(false)}
                />
            )}

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default Agents;
