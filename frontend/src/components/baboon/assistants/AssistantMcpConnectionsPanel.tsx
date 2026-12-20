// ============================================================
// SAVANNAZ BABOON - AGENTES - ABA "CONTAS CONECTADAS"
// ============================================================
//
// Qualquer acesso a Agentes. Servidores MCP com login por pessoa
// (OAuth): cada pessoa conecta a própria conta, e os agentes chamam
// o servidor com o acesso dela. O token fica cifrado no Lion, ligado
// à pessoa; ninguém mais usa.
//
// Conectar leva ao login do servidor; a volta cai em
// /agentes/mcp-retorno, que conclui e retorna para esta aba.
// ============================================================

import { KeyRound, LogIn, RefreshCw, Unlink } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { McpConnection } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { AgentCard, AgentHeaderActions } from "./agentUi";
import { formatAssistantDate } from "./assistantFormat";
import { mcpReturnUri } from "./mcpFormat";
import { t } from "../../../i18n/index.ts";

export default function AssistantMcpConnectionsPanel() {
    const { confirm, notify } = useInteraction();
    const [busyId, setBusyId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const connections = useMcpResource(baboonAssistantsApi.listMcpConnections, {
        enabled: true,
        errorMessage: t("Não foi possível carregar as contas conectadas."),
    });
    const list = connections.data ?? [];

    const connect = async (item: McpConnection) => {
        setBusyId(item.server_id);
        setActionError("");
        try {
            const start = await baboonAssistantsApi.connectMcpServer(item.server_id, mcpReturnUri());
            window.location.assign(start.authorization_url);
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível iniciar o login.")));
            setBusyId(null);
        }
    };

    const disconnect = async (item: McpConnection) => {
        const accepted = await confirm({
            title: t("Desconectar conta?"),
            description: t("Os agentes deixam de chamar este servidor com a sua conta até você conectar de novo."),
            detail: item.name,
            confirmLabel: t("Desconectar"),
            tone: "danger",
        });
        if (!accepted) return;
        setBusyId(item.server_id);
        setActionError("");
        try {
            await baboonAssistantsApi.disconnectMcpServer(item.server_id);
            notify({ title: t("Conta desconectada"), message: item.name, tone: "success" });
            await connections.reload();
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível desconectar a conta.")));
        } finally {
            setBusyId(null);
        }
    };

    return (
        <section className="agent-page-section" aria-label={t("Minhas contas")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={connections.loading} loadingLabel={t("Atualizando")} onClick={() => void connections.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
            </AgentHeaderActions>
            <p className="agent-page-lead">{t("Servidores MCP que pedem a sua própria conta. Os agentes usam o seu acesso só nas suas perguntas.")}</p>
            {connections.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Contas desatualizadas")}
                    message={connections.error}
                    action={{ label: t("Tentar de novo"), onClick: connections.reload, busy: connections.loading }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title={t("Ação não concluída")} message={actionError} onDismiss={() => setActionError("")} />}

            {!connections.loading && !connections.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<KeyRound size={20} strokeWidth={1.8} />}
                    title={t("Nenhum servidor pede conta")}
                    description={t("Quando um servidor MCP usar login por pessoa, ele aparece aqui para você conectar.")}
                />
            ) : (
                <ul className="agent-grid agent-grid--grid" aria-busy={connections.loading} aria-label={t("Contas conectadas")}>
                    {list.map((item) => (
                        <AgentCard
                            key={item.server_id}
                            className="mcp-connection-card"
                            busy={busyId === item.server_id}
                            icon={<KeyRound size={22} strokeWidth={1.8} />}
                            title={item.name}
                            description={item.connected
                                ? item.expires_at
                                    ? t("O acesso atual vale até {expires_at}. O Lion renova sozinho quando o servidor permite.", { expires_at: formatAssistantDate(item.expires_at) })
                                    : t("Os agentes chamam este servidor com a sua conta.")
                                : t("Os agentes não chamam este servidor nas suas perguntas até você conectar.")}
                            status={item.connected
                                ? { label: t("Conectada"), tone: "success" }
                                : { label: t("Não conectada"), tone: "warning" }}
                            primary={(
                                <Button
                                    variant={item.connected ? "secondary" : "primary"}
                                    size="sm"
                                    busy={busyId === item.server_id}
                                    loadingLabel={t("Abrindo")}
                                    onClick={() => void connect(item)}
                                >
                                    <LogIn size={15} aria-hidden="true" />{item.connected ? t("Conectar de novo") : t("Conectar")}
                                </Button>
                            )}
                            actions={item.connected ? (
                                <Button variant="ghost" size="sm" disabled={busyId === item.server_id} onClick={() => void disconnect(item)}>
                                    <Unlink size={15} aria-hidden="true" />{t("Desconectar")}
                                </Button>
                            ) : undefined}
                        />
                    ))}
                </ul>
            )}
        </section>
    );
}
