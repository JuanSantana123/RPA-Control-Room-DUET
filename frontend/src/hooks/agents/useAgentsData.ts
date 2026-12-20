// ============================================================
// SAVANNAZ CORE - AGENTS - DATA HOOK
// ============================================================
//
// Hook responsável pela camada operacional da área de
// Devices/Agents.
//
// Responsabilidade:
// - carregar os Agents cadastrados;
// - controlar loading e mensagens de erro;
// - controlar o formulário de cadastro;
// - cadastrar um novo Agent;
// - excluir um Agent;
// - baixar o pacote de instalação de um Agent.
//
// Integrações:
// - GET    /agents
// - POST   /agents
// - DELETE /agents/{agent_id}
// - GET    /agents/{agent_id}/download
//
// Este hook NÃO:
// - renderiza cards;
// - renderiza formulário;
// - define layout;
// - possui responsabilidade visual.
//
// O comportamento foi extraído de pages/Agents.tsx preservando
// os endpoints, mensagens e fluxo atualmente utilizados.
// ============================================================

import {
    useCallback,
    useEffect,
    useRef,
    useState,
} from "react";

import api from "../../services/api";

import type {
    Agent,
    AgentCreateState,
    AgentProvisioning,
    AgentProvisioningListResponse,
    AgentAiRunMode,
    AgentWorkloadRole,
} from "../../types/agents";
import { getApiErrorDetails, getApiErrorMessage } from "../../utils/apiErrors";
import { useInteraction } from "../../context/useInteraction";
import { usePollingTask } from "../async/usePollingTask";
import {
    downloadProvisioningInstaller,
    PROVISIONING_POLL_INTERVAL_MS,
    ProvisioningRejectedError,
    startAgentProvisioning,
    type ProvisioningHttpClient,
} from "../../utils/agentProvisioning";
import { deliverInstallerDownload } from "../../utils/installerDownload";
import { listarDeviceCredentials } from "../../services/deviceCredentialsApi";
import type { DeviceCredential } from "../../types/deviceCredentials";
import { t } from "../../i18n/index.ts";

/**
 * Opção segura para associar uma Credencial de Dispositivo ao Device.
 * Contém somente metadados: nenhum campo secreto é mantido no estado.
 */
export interface ExecutionCredentialOption {
    id: number;
    name: string;
    identity: string;
}

const toExecutionCredentialOption = (
    credential: DeviceCredential,
): ExecutionCredentialOption => ({
    id: credential.id,
    name: credential.name,
    identity: credential.domain
        ? `${credential.domain}\\${credential.username}`
        : credential.username,
});


const provisioningClient: ProvisioningHttpClient = {
    post: async (url, data, config) => {
        const response = await api.post(url, data, config);
        return {
            data: response.data,
            headers: response.headers as unknown as Record<string, unknown>,
        };
    },
};


// ============================================================
// HOOK
// ============================================================

interface UseAgentsDataOptions {
    provisioningEnabled?: boolean;
    // Habilita a leitura das Credenciais de Dispositivo usadas no seletor
    // de credencial de execução. Exige Agents:edit e DeviceCredentials:view.
    executionCredentialsEnabled?: boolean;
}

export function useAgentsData({
    provisioningEnabled = true,
    executionCredentialsEnabled = false,
}: UseAgentsDataOptions = {}) {

    const { confirm, notify } = useInteraction();

    // ========================================================
    // AGENTS
    // ========================================================

    const [
        agents,
        setAgents,
    ] = useState<Agent[]>([]);

    const [provisionings, setProvisionings] = useState<AgentProvisioning[]>([]);
    const [selectedProvisioningId, setSelectedProvisioningId] = useState<string | null>(null);
    const [provisioningTrackingEnabled, setProvisioningTrackingEnabled] = useState(true);
    const trackedProvisioningId = useRef<string | null>(null);
    const provisioningListInFlight = useRef(false);
    const provisioningDownloadsInFlight = useRef(new Set<string>());


    // ========================================================
    // CARREGAMENTO / ERRO
    // ========================================================

    const [
        loading,
        setLoading,
    ] = useState(true);


    const [
        catalogError,
        setCatalogError,
    ] = useState("");

    const [
        operationError,
        setOperationError,
    ] = useState("");

    const [createState, setCreateState] = useState<AgentCreateState>({ status: "idle" });
    const createRequestInFlight = useRef(false);

    const [
        operationErrorKind,
        setOperationErrorKind,
    ] = useState<"create" | "operation">("operation");

    const reportOperationError = (
        message: string,
        kind: "create" | "operation" = "operation",
    ) => {
        setOperationError(message);
        setOperationErrorKind(kind);
    };

    const clearOperationError = () => {
        setOperationError("");
        setCreateState((current) => current.status === "failed" ? { status: "idle" } : current);
    };
    const error = operationError || catalogError;
    const errorKind = operationError ? operationErrorKind : "catalog";
    const clearError = () => {
        setOperationError("");
        setCatalogError("");
        setCreateState((current) => current.status === "failed" ? { status: "idle" } : current);
    };
    const [updatingAvailability, setUpdatingAvailability] = useState<string | null>(null);
    const [updatingWorkloadRole, setUpdatingWorkloadRole] = useState<string | null>(null);
    const [updatingAiSettings, setUpdatingAiSettings] = useState<string | null>(null);
    const [updatingCredential, setUpdatingCredential] = useState<string | null>(null);

    // ========================================================
    // CREDENCIAIS DE DISPOSITIVO (OPÇÕES DO SELETOR)
    // ========================================================
    //
    // GET /vault/device-credentials
    //
    // O erro desta leitura é mantido separado do catálogo e das
    // mutações: uma falha aqui não esconde os Devices.
    // ========================================================

    const [executionCredentials, setExecutionCredentials] = useState<ExecutionCredentialOption[]>([]);
    const [executionCredentialsLoading, setExecutionCredentialsLoading] = useState(executionCredentialsEnabled);
    const [executionCredentialsError, setExecutionCredentialsError] = useState("");

    // Leitura sem setState síncrono: o estado de carregamento é ligado por
    // quem inicia a leitura (estado inicial ou ação explícita do usuário).
    const buscarCredenciaisExecucao = useCallback(async () => {
        if (!executionCredentialsEnabled) return;
        try {
            const data = await listarDeviceCredentials();
            if (data.status !== "success" || !Array.isArray(data.credentials)) {
                throw new Error(data.message || t("Não foi possível carregar as Credenciais de Dispositivo."));
            }
            setExecutionCredentials(
                data.credentials
                    .map(toExecutionCredentialOption)
                    .sort((a, b) => a.name.localeCompare(b.name, "pt-BR")),
            );
            setExecutionCredentialsError("");
        } catch (err) {
            // Mantém a última lista válida e expõe o erro para nova tentativa.
            setExecutionCredentialsError(getApiErrorMessage(
                err,
                t("Não foi possível carregar as Credenciais de Dispositivo."),
            ));
        } finally {
            setExecutionCredentialsLoading(false);
        }
    }, [executionCredentialsEnabled]);

    useEffect(() => {
        if (!executionCredentialsEnabled) return undefined;
        // Mesmo padrão de useDeviceCredentials: a leitura inicial ocorre
        // fora do ciclo síncrono do effect.
        const initialLoad = window.setTimeout(() => {
            void buscarCredenciaisExecucao();
        }, 0);
        return () => window.clearTimeout(initialLoad);
    }, [buscarCredenciaisExecucao, executionCredentialsEnabled]);

    const carregarCredenciaisExecucao = async () => {
        if (!executionCredentialsEnabled) return;
        setExecutionCredentialsLoading(true);
        await buscarCredenciaisExecucao();
    };
    const [refreshing, setRefreshing] = useState(false);
    const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
    const requestSequence = useRef(0);


    const [
        creatingAgent,
        setCreatingAgent,
    ] = useState(false);


    // ========================================================
    // BUSCAR AGENTS
    // ========================================================
    //
    // GET /agents
    //
    // Mantém dados úteis durante falhas de atualização, cancela requisições
    // obsoletas e pausa o polling quando a aba não está visível.
    // ========================================================

    const carregarAgentsComSinal = async (
        background = false,
        signal?: AbortSignal,
    ) => {
        const requestId = ++requestSequence.current;
        if (background) setRefreshing(true);

        try {
            const response = await api.get("/agents", { signal });
            if (requestId !== requestSequence.current) return;

            setAgents(response.data.agents ?? []);
            setLastUpdated(new Date());
            setCatalogError("");
            return (response.data.agents ?? []) as Agent[];
        } catch (err) {
            if (signal?.aborted || requestId !== requestSequence.current) return;
            setCatalogError(getApiErrorMessage(
                err,
                agents.length > 0
                    ? t("Não foi possível atualizar a saúde dos Devices. Os últimos dados válidos foram preservados.")
                    : t("Não foi possível carregar os Devices."),
            ));
            return null;
        } finally {
            if (!signal?.aborted && requestId === requestSequence.current) {
                setLoading(false);
                setRefreshing(false);
            }
        }
    };

    usePollingTask(
        async (signal) => { await carregarAgentsComSinal(agents.length > 0, signal); },
        { intervalMs: 10_000 },
    );

    const carregarAgents = async () => { await carregarAgentsComSinal(true); };

    const reloadProvisioning = async (signal?: AbortSignal) => {
        if (!provisioningEnabled) return [];
        if (provisioningListInFlight.current) return null;
        provisioningListInFlight.current = true;
        try {
            const response = await api.get<AgentProvisioningListResponse>(
                "/agents/provisioning",
                { signal },
            );
            const pending = response.data.provisionings ?? [];
            setProvisionings(pending);

            const trackedId = trackedProvisioningId.current;
            if (!trackedId) {
                setProvisioningTrackingEnabled(pending.length > 0);
                return pending;
            }
            const tracked = pending.find((item) => item.agent_id === trackedId);
            if (tracked) {
                setProvisioningTrackingEnabled(true);
                setCreateState((current) => {
                    if (current.status === "building" || current.status === "downloaded") return current;
                    return {
                        status: tracked.status === "expired" ? "expired" : "waiting",
                        agentId: trackedId,
                    };
                });
                return pending;
            }

            const detail = await api.get(`/agents/${trackedId}`, { signal });
            if (detail.data.status === "success" && detail.data.agent?.last_heartbeat) {
                setCreateState({ status: "connected", agentId: trackedId });
                setProvisioningTrackingEnabled(false);
                await carregarAgentsComSinal(true, signal);
            } else {
                setProvisioningTrackingEnabled(true);
            }
            return pending;
        } catch (err) {
            if (signal?.aborted) return null;
            console.error("Erro ao acompanhar provisionamento:", err);
            return null;
        } finally {
            provisioningListInFlight.current = false;
        }
    };

    usePollingTask(
        async (signal) => { await reloadProvisioning(signal); },
        {
            enabled: provisioningEnabled && provisioningTrackingEnabled,
            intervalMs: PROVISIONING_POLL_INTERVAL_MS,
        },
    );


    // ========================================================
    // CADASTRAR AGENT
    // ========================================================

    const cadastrarAgent =
        async () => {

            if (createRequestInFlight.current) return;
            let createdAgentId = "";
            setCreateState({ status: "creating" });
            setProvisioningTrackingEnabled(true);

            try {

                createRequestInFlight.current = true;
                setCreatingAgent(
                    true
                );


                clearOperationError();


                createdAgentId = await startAgentProvisioning({
                    client: provisioningClient,
                    deliver: deliverInstallerDownload,
                    onStage: (status, agentId) => {
                        if (agentId) {
                            createdAgentId = agentId;
                            if (status === "building") provisioningDownloadsInFlight.current.add(agentId);
                            if (status === "downloaded") provisioningDownloadsInFlight.current.delete(agentId);
                            trackedProvisioningId.current = agentId;
                            setSelectedProvisioningId(agentId);
                            setCreateState({ status, agentId } as AgentCreateState);
                            return;
                        }
                        setCreateState({ status: "creating" });
                    },
                });
                await reloadProvisioning();


            } catch (err) {

                const rejection = err instanceof ProvisioningRejectedError ? err : undefined;
                const details = getApiErrorDetails(
                        err,
                        t("O dispositivo não pôde ser cadastrado. Verifique a configuração do Control Room e tente novamente."),
                    );
                const message = rejection?.message ?? details.message;
                reportOperationError(message, "create");
                setCreateState({
                    status: "failed",
                    agentId: createdAgentId || undefined,
                    failure: {
                        code: rejection?.code ?? (details.status ? `http_${details.status}` : "agent_provisioning_failed"),
                        message,
                        requestId: details.requestId,
                        retryable: details.retryable,
                    },
                });

            } finally {

                if (createdAgentId) provisioningDownloadsInFlight.current.delete(createdAgentId);

                createRequestInFlight.current = false;

                setCreatingAgent(
                    false
                );
            }
        };

    const redownloadProvisioning = async (agentId: string) => {
        if (provisioningDownloadsInFlight.current.has(agentId)) return false;
        provisioningDownloadsInFlight.current.add(agentId);
        try {
            trackedProvisioningId.current = agentId;
            setProvisioningTrackingEnabled(true);
            setSelectedProvisioningId(agentId);
            setCreateState({ status: "building", agentId });
            await downloadProvisioningInstaller({
                client: provisioningClient,
                agentId,
                deliver: deliverInstallerDownload,
            });
            setCreateState({ status: "downloaded", agentId });
            setCreateState({ status: "waiting", agentId });
            await reloadProvisioning();
            return true;
        } catch (err) {
            const details = getApiErrorDetails(
                err,
                t("Não foi possível gerar novamente o instalador deste dispositivo."),
            );
            setCreateState({
                status: "failed",
                agentId,
                failure: {
                    code: details.status ? `http_${details.status}` : "installer_download_failed",
                    message: details.message,
                    requestId: details.requestId,
                    retryable: details.retryable,
                },
            });
            reportOperationError(details.message, "create");
            return false;
        } finally {
            provisioningDownloadsInFlight.current.delete(agentId);
        }
    };

    const selectProvisioning = (agentId: string) => {
        trackedProvisioningId.current = agentId;
            setProvisioningTrackingEnabled(true);
        setSelectedProvisioningId(agentId);
        const selected = provisionings.find((item) => item.agent_id === agentId);
        setCreateState({
            status: selected?.status === "expired" ? "expired" : "waiting",
            agentId,
        });
    };

    const cancelProvisioning = async (agentId: string) => {
        const confirmed = await confirm({
            title: t("Cancelar este provisionamento?"),
            description: t("O instalador já baixado deixará de ser válido e a identidade pendente será removida."),
            confirmLabel: t("Cancelar provisionamento"),
            tone: "danger",
        });
        if (!confirmed) return false;
        try {
            const response = await api.delete(`/agents/${agentId}/provisioning`);
            if (response.data.status !== "success") {
                throw new Error(response.data.message || t("Não foi possível cancelar o provisionamento."));
            }
            setProvisionings((current) => current.filter((item) => item.agent_id !== agentId));
            if (trackedProvisioningId.current === agentId) {
                setCreateState({ status: "cancelled", agentId });
                trackedProvisioningId.current = null;
                setProvisioningTrackingEnabled(provisionings.some((item) => item.agent_id !== agentId));
            }
            return true;
        } catch (err) {
            reportOperationError(getApiErrorMessage(
                err,
                t("Não foi possível cancelar o provisionamento."),
            ));
            return false;
        }
    };

    



    // ========================================================
    // ALTERAR AMBIENTE DO AGENT
    // ========================================================
    //
    // PATCH /agents/{agent_id}/environment
    //
    // A alteração é persistida pelo Control Room.
    // O frontend apenas atualiza sua cópia local após a
    // confirmação de sucesso da API.
    // ========================================================

    const alterarAmbienteAgent =
        async (
            agentId: string,
            environment:
                "development" |
                "production"
        ) => {

            try {

                clearOperationError();

                const response =
                    await api.patch(
                        `/agents/${agentId}/environment`,
                        {
                            environment,
                        }
                    );


                if (
                    response.data.status !==
                    "success"
                ) {

                    reportOperationError(
                        response.data.message ||
                        t("Não foi possível alterar o ambiente do Device.")
                    );

                    return;
                }


                // Atualiza somente o Agent modificado,
                // sem recarregar toda a página.
                setAgents(
                    (agentsAtuais) =>
                        agentsAtuais.map(
                            (agent) =>
                                agent.agent_id === agentId
                                    ? {
                                        ...agent,
                                        environment,
                                    }
                                    : agent
                        )
                );

            } catch (err) {

                console.error(
                    "Erro ao alterar ambiente do Agent:",
                    err
                );

                reportOperationError(getApiErrorMessage(
                    err,
                    t("Não foi possível alterar o ambiente do dispositivo.")
                ));
            }
        };



    
    // ========================================================
    // ALTERAR DISPLAY DO AGENT
    // ========================================================
    //
    // PATCH /agents/{agent_id}/display
    //
    // Persiste no Control Room a configuração de display
    // desejada para este Device.
    //
    // A aplicação física da resolução pelo RPA-Agent será
    // integrada posteriormente.
    // ========================================================

    const alterarDisplayAgent =
        async (
            agentId: string,
            width: number,
            height: number,
            scale: number
        ) => {

            try {

                clearOperationError();


                const response =
                    await api.patch(
                        `/agents/${agentId}/display`,
                        {
                            width,
                            height,
                            scale,
                        }
                    );


                if (
                    response.data.status !==
                    "success"
                ) {

                    reportOperationError(
                        response.data.message ||
                        t("Não foi possível alterar o display do Device.")
                    );

                    return;
                }


                // Atualiza somente o Device modificado.
                //
                // Mantemos a telemetria atual intacta porque
                // display_current representa o estado REAL da
                // máquina, e não o valor que acabamos de desejar.
                setAgents(
                    (agentsAtuais) =>
                        agentsAtuais.map(
                            (agent) =>
                                agent.agent_id === agentId
                                    ? {
                                        ...agent,
                                        display_width: width,
                                        display_height: height,
                                        display_scale: scale,
                                    }
                                    : agent
                        )
                );

            } catch (err) {

                console.error(
                    "Erro ao alterar display do Agent:",
                    err
                );


                reportOperationError(getApiErrorMessage(
                    err,
                    t("Não foi possível alterar a configuração de display do dispositivo.")
                ));
            }
        };

    // PATCH /agents/{agent_id}/workload-role
    // O servidor recusa tirar RPA de um Device com robô na fila, em
    // execução ou com agendamento ativo; a mensagem dele é exibida.
    const alterarFuncaoAgent = async (
        agentId: string,
        workloadRole: AgentWorkloadRole,
    ) => {
        try {
            clearOperationError();
            setUpdatingWorkloadRole(agentId);
            const response = await api.patch(`/agents/${agentId}/workload-role`, {
                workload_role: workloadRole,
            });

            if (response.data.status !== "success") {
                reportOperationError(response.data.message || t("Não foi possível alterar a Função do Device."));
                return false;
            }

            const updatedAgent = response.data.agent as Agent;
            setAgents((current) => current.map((agent) => (
                agent.agent_id === agentId
                    ? {
                        ...updatedAgent,
                        execution_credential_id:
                            updatedAgent.execution_credential_id
                            ?? agent.execution_credential_id
                            ?? null,
                    }
                    : agent
            )));
            notify({
                tone: "success",
                title: t("Função alterada"),
                message: response.data.message,
            });
            return true;
        } catch (err) {
            reportOperationError(getApiErrorMessage(
                err,
                t("Não foi possível alterar a Função do Device."),
            ));
            return false;
        } finally {
            setUpdatingWorkloadRole(null);
        }
    };

    // PATCH /agents/{agent_id}/ai-settings
    // Modo (sem tela/sessão aberta) e perguntas ao mesmo tempo (1 a 32).
    // O Cheetah recebe o novo limite no próximo heartbeat.
    const alterarIaAgent = async (
        agentId: string,
        aiRunMode: AgentAiRunMode,
        aiMaxConcurrent: number,
    ) => {
        try {
            clearOperationError();
            setUpdatingAiSettings(agentId);
            const response = await api.patch(`/agents/${agentId}/ai-settings`, {
                ai_run_mode: aiRunMode,
                ai_max_concurrent: aiMaxConcurrent,
            });

            if (response.data.status !== "success") {
                reportOperationError(response.data.message || t("Não foi possível alterar a IA do Device."));
                return false;
            }

            const updatedAgent = response.data.agent as Agent;
            setAgents((current) => current.map((agent) => (
                agent.agent_id === agentId
                    ? {
                        ...updatedAgent,
                        execution_credential_id:
                            updatedAgent.execution_credential_id
                            ?? agent.execution_credential_id
                            ?? null,
                    }
                    : agent
            )));
            notify({
                tone: "success",
                title: t("IA do Device alterada"),
                message: response.data.message,
            });
            return true;
        } catch (err) {
            reportOperationError(getApiErrorMessage(
                err,
                t("Não foi possível alterar a IA do Device."),
            ));
            return false;
        } finally {
            setUpdatingAiSettings(null);
        }
    };

    const alterarDisponibilidadeAgent = async (
        agentId: string,
        acceptingWork: boolean,
        reason: string | null,
    ) => {
        try {
            clearOperationError();
            setUpdatingAvailability(agentId);
            const response = await api.patch(`/agents/${agentId}/availability`, {
                accepting_work: acceptingWork,
                reason,
            });

            if (response.data.status !== "success") {
                reportOperationError(response.data.message || t("Não foi possível alterar a disponibilidade do Device."));
                return false;
            }

            const updatedAgent = response.data.agent as Agent;
            // A resposta de disponibilidade usa o serializer de consulta,
            // que não traz a referência da credencial de execução. Mantém
            // o valor já conhecido para o card não exibir "Não configurada".
            setAgents((current) => current.map((agent) => (
                agent.agent_id === agentId
                    ? {
                        ...updatedAgent,
                        execution_credential_id:
                            updatedAgent.execution_credential_id
                            ?? agent.execution_credential_id
                            ?? null,
                    }
                    : agent
            )));
            notify({
                tone: "success",
                title: acceptingWork ? t("Device liberado") : t("Manutenção ativada"),
                message: response.data.message,
            });
            return true;
        } catch (err) {
            reportOperationError(getApiErrorMessage(
                err,
                t("Não foi possível alterar a disponibilidade do Device."),
            ));
            return false;
        } finally {
            setUpdatingAvailability(null);
        }
    };
    // ========================================================
    // ASSOCIAR CREDENCIAL WINDOWS DE EXECUÇÃO
    // ========================================================
    //
    // PATCH /agents/{agent_id}/execution-credential
    //
    // Envia somente o ID da Credencial de Dispositivo. O Control Room
    // valida escopo "device" e tipo "windows"; nenhuma senha trafega.
    // ========================================================

    const alterarCredencialExecucaoAgent = async (
        agentId: string,
        credentialId: number,
    ) => {
        try {
            clearOperationError();
            setUpdatingCredential(agentId);
            const response = await api.patch(`/agents/${agentId}/execution-credential`, {
                credential_id: credentialId,
            });

            if (response.data?.status !== "success") {
                reportOperationError(
                    response.data?.message || t("Não foi possível associar a credencial Windows ao Device."),
                );
                return false;
            }

            const associatedId = typeof response.data.execution_credential_id === "number"
                ? response.data.execution_credential_id
                : credentialId;
            setAgents((current) => current.map((agent) => (
                agent.agent_id === agentId
                    ? { ...agent, execution_credential_id: associatedId }
                    : agent
            )));
            notify({
                tone: "success",
                title: t("Credencial associada"),
                message: response.data.message,
            });
            return true;
        } catch (err) {
            reportOperationError(getApiErrorMessage(
                err,
                t("Não foi possível associar a credencial Windows ao Device."),
            ));
            return false;
        } finally {
            setUpdatingCredential(null);
        }
    };

    // ========================================================
    // EXCLUIR AGENT
    // ========================================================

    const excluirAgent =
        async (
            agentId: string,
            agentName: string
        ) => {

            // Mantém exatamente a confirmação existente.
            const confirmar = await confirm({
                title: t("Excluir o Device “{agentName}”?", { agentName }),
                description: t("O Device deixará de receber novas automações e será removido do gerenciamento do Control Room."),
                detail: t("Confirme que não existem execuções em andamento nem agendamentos dependentes deste Device."),
                confirmLabel: t("Excluir Device"),
                tone: "danger",
            });


            if (!confirmar) {
                return;
            }


            try {

                const response =
                    await api.delete(
                        `/agents/${agentId}`
                    );


                if (
                    response.data.status ===
                    "success"
                ) {

                    // Remove somente o Agent excluído da
                    // lista atualmente exibida.
                    setAgents(
                        (agentsAtuais) =>
                            agentsAtuais.filter(
                                (agent) =>
                                    agent.agent_id !==
                                    agentId
                            )
                    );

                } else {

                    reportOperationError(
                        response.data.message ||
                        t("Não foi possível excluir o dispositivo.")
                    );
                }

            } catch (err) {

                console.error(
                    "Erro ao excluir Agent:",
                    err
                );


                reportOperationError(getApiErrorMessage(
                    err,
                    t("Não foi possível excluir o dispositivo.")
                ));
            }
        };


    // ========================================================
    // BAIXAR AGENT
    // ========================================================
    //
    // Solicita ao Control Room o pacote específico do Agent,
    // cria uma URL temporária no navegador e dispara o download.
    // ========================================================

    const baixarAgent =
        async (
            agentId: string
        ) => {

            try {
                await downloadProvisioningInstaller({
                    client: provisioningClient,
                    agentId,
                    deliver: deliverInstallerDownload,
                });

            } catch (err) {

                console.error(
                    "Erro ao baixar Agent:",
                    err
                );


                reportOperationError(getApiErrorMessage(
                    err,
                    t("Não foi possível gerar o instalador deste dispositivo.")
                ));
            }
        };


    // ========================================================
    // CONTRATO PÚBLICO
    // ========================================================

    return {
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
        updatingCredential,
        executionCredentials,
        executionCredentialsLoading,
        executionCredentialsError,
        carregarCredenciaisExecucao,
        alterarCredencialExecucaoAgent,
        refreshing,
        lastUpdated,
        carregarAgents,
        reloadProvisioning,
        alterarAmbienteAgent,
        alterarDisponibilidadeAgent,
        alterarFuncaoAgent,
        alterarIaAgent,
        alterarDisplayAgent,
        cadastrarAgent,
        redownloadProvisioning,
        selectProvisioning,
        cancelProvisioning,
        excluirAgent,
        baixarAgent,
    };
}
