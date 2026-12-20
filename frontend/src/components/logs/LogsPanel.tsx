import { FileClock, ScrollText } from "lucide-react";

import type { SystemLog } from "../../types/logs";

import EmptyState from "../ui/EmptyState";
import PanelHeader from "../ui/PanelHeader";

import { getLogPresentation } from "./logPresentation";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";


function formatTimestamp(value: string) {
    const date = new Date(value);

    return Number.isNaN(date.getTime())
        ? value || t("Horário não informado")
        : date.toLocaleString(intlLocale());
}


function levelClass(level: string) {
    const normalized = level.toLowerCase();

    return [
        "success",
        "warning",
        "error",
        "critical",
        "debug",
    ].includes(normalized)
        ? normalized
        : "info";
}


function categoryLabel(category?: string | null) {
    switch (category?.toUpperCase()) {
        case "SYSTEM":
            return t("Sistema");

        case "AUDIT":
            return t("Auditoria");

        case "SECURITY":
            return t("Segurança");

        case "INTEGRATION":
            return t("Integração");

        default:
            return category || t("Sistema");
    }
}


interface LogsPanelProps {
    logs: SystemLog[];
    loading: boolean;
    error: string;
    filtered: boolean;
    total: number;
    truncated: boolean;
}


export default function LogsPanel({
    logs,
    loading,
    error,
    filtered,
    total,
    truncated,
}: LogsPanelProps) {
    return (
        <section
            className="logs-panel"
            aria-busy={loading}
            aria-labelledby="logs-panel-title"
        >
            <PanelHeader
                titleId="logs-panel-title"
                icon={<ScrollText />}
                title={t("Registros recentes")}
                description={
                    truncated
                        ? t("Exibindo os 500 mais recentes de {total} eventos. Escolha um período menor para ver os demais.", { total })
                        : t("{total} eventos disponíveis nesta leitura", { total })
                }
                actions={
                    <span
                        className="logs-panel-count"
                        aria-label={t("{total} registros", { total: logs.length })}
                    >
                        {logs.length}
                    </span>
                }
            />

            {loading ? (
                <div
                    className="logs-loading-state"
                    role="status"
                >
                    <span className="logs-state-icon">
                        <FileClock size={21} />
                    </span>

                    {t("Carregando registros...")}
                </div>
            ) : logs.length === 0 ? (
                <EmptyState
                    icon={<FileClock />}
                    title={
                        filtered
                            ? t("Nenhum registro corresponde aos filtros")
                            : t("Nenhum registro disponível")
                    }
                    description={
                        error
                            ? t("A última atualização falhou. Os registros anteriores não estavam disponíveis.")
                            : filtered
                              ? t("Ajuste a pesquisa ou o nível para ampliar os resultados.")
                              : t("Os eventos operacionais do Control Room aparecerão aqui.")
                    }
                />
            ) : (
                <div
                    className="logs-list"
                    role="log"
                    aria-live="off"
                >
                    {logs.map((log, index) => {
                        const presentation = getLogPresentation(log);

                        return (
                            <article
                                className="logs-entry"
                                key={`${log.timestamp}-${index}`}
                            >
                                <time
                                    className="logs-timestamp"
                                    dateTime={log.timestamp}
                                >
                                    {formatTimestamp(log.timestamp)}
                                </time>

                                <span
                                    className={
                                        `logs-level logs-level-${levelClass(log.level)}`
                                    }
                                >
                                    {log.level || "INFO"}
                                </span>

                                <div className="logs-entry__content">
                                    <pre className="logs-message">
                                        {presentation.headline}

                                        {presentation.detail
                                            ? `\n${presentation.detail}`
                                            : ""}
                                    </pre>

                                    {(
                                        log.event
                                        || log.request_id
                                        || log.service
                                        || log.actor_username
                                        || log.resource_name
                                        || log.status
                                        || log.client_ip
                                    ) && (
                                        <div
                                            className="logs-entry__metadata"
                                            aria-label={t("Metadados do registro")}
                                        >
                                            {log.actor_username && (
                                                <code>
                                                    {presentation.actorLabel}:{" "}
                                                    {log.actor_username}
                                                </code>
                                            )}

                                            {log.resource_name && (
                                                <code>
                                                    {presentation.resourceLabel}:{" "}
                                                    {log.resource_name}
                                                </code>
                                            )}

                                            {presentation.statusLabel && (
                                                <code>
                                                    {t("status: {statusLabel}", { statusLabel: presentation.statusLabel })}
                                                </code>
                                            )}

                                            {log.category && (
                                                <code>
                                                    {t("categoria: {category}", { category: categoryLabel(log.category) })}
                                                </code>
                                            )}

                                            {log.component && (
                                                <code>
                                                    {t("componente: {component}", { component: log.component })}
                                                </code>
                                            )}

                                            {log.event && (
                                                <code>
                                                    {t("evento técnico: {event}", { event: log.event })}
                                                </code>
                                            )}

                                            {log.service && (
                                                <code>
                                                    {t("serviço: {service}", { service: log.service })}
                                                </code>
                                            )}

                                            {log.client_ip && (
                                                <code>
                                                    {t("origem: {client_ip}", { client_ip: log.client_ip })}
                                                </code>
                                            )}

                                            {log.request_id && (
                                                <code>
                                                    {t("referência: {request_id}", { request_id: log.request_id })}
                                                </code>
                                            )}
                                        </div>
                                    )}
                                </div>
                            </article>
                        );
                    })}
                </div>
            )}

            <footer className="logs-panel-footer">
                <span>{t("Conteúdo exibido como texto não confiável.")}</span>
                <span>{t("Mais recentes primeiro")}</span>
            </footer>
        </section>
    );
}