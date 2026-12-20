import { Clock3, Download, ExternalLink, Trash2 } from "lucide-react";

import type { AgentProvisioning } from "../../types/agents";
import { Button, IconButton } from "../ui/Button";
import { t } from "../../i18n/index.ts";

interface AgentProvisioningTrayProps {
    provisionings: AgentProvisioning[];
    selectedId: string | null;
    onOpen: (agentId: string) => void;
    onRedownload: (agentId: string) => void | Promise<void>;
    onCancel: (agentId: string) => void | Promise<void>;
}

export default function AgentProvisioningTray({
    provisionings,
    selectedId,
    onOpen,
    onRedownload,
    onCancel,
}: AgentProvisioningTrayProps) {
    if (provisionings.length === 0) return null;

    return (
        <section className="agent-provisioning-tray content-panel" aria-labelledby="agent-provisioning-tray-title">
            <div className="agent-provisioning-tray__heading ui-panel-header">
                <div>
                    <span className="page-eyebrow">{t("Instalação em andamento")}</span>
                    <h2 id="agent-provisioning-tray-title">{t("Provisionamentos pendentes")}</h2>
                    <p>{t("Estes dispositivos só entram na visão operacional depois do primeiro heartbeat.")}</p>
                </div>
                <span className="agent-provisioning-tray__count">{provisionings.length}</span>
            </div>

            <div className="agent-provisioning-tray__list">
                {provisionings.map((item) => {
                    const expired = item.status === "expired";
                    return (
                        <article
                            key={item.agent_id}
                            className={`agent-provisioning-tray__item${selectedId === item.agent_id ? " is-selected" : ""}`}
                        >
                            <button
                                type="button"
                                className="agent-provisioning-tray__summary"
                                aria-label={t("Abrir acompanhamento de {name}", { name: item.name })}
                                onClick={() => onOpen(item.agent_id)}
                            >
                                <span className={`agent-provisioning-tray__icon${expired ? " is-expired" : ""}`}>
                                    <Clock3 size={18} aria-hidden="true" />
                                </span>
                                <span>
                                    <strong>{item.name}</strong>
                                    <code>{item.agent_id}</code>
                                </span>
                                <span className={`agent-provisioning-tray__status${expired ? " is-expired" : ""}`}>
                                    {expired ? t("Vínculo expirado") : t("Aguardando instalação")}
                                </span>
                            </button>
                            <div className="agent-provisioning-tray__actions">
                                <Button size="sm" variant="ghost" onClick={() => onOpen(item.agent_id)}>
                                    <ExternalLink size={15} aria-hidden="true" />
                                    {t("Abrir acompanhamento")}
                                </Button>
                                <Button size="sm" variant="secondary" onClick={() => void onRedownload(item.agent_id)}>
                                    <Download size={15} aria-hidden="true" />
                                    {t("Baixar novamente")}
                                </Button>
                                <IconButton
                                    size="sm"
                                    variant="danger"
                                    label={t("Cancelar provisionamento de {name}", { name: item.name })}
                                    tooltip={t("Cancelar")}
                                    icon={<Trash2 size={15} aria-hidden="true" />}
                                    onClick={() => void onCancel(item.agent_id)}
                                />
                                <span className="sr-only">{t("Cancelar")}</span>
                            </div>
                        </article>
                    );
                })}
            </div>
        </section>
    );
}
