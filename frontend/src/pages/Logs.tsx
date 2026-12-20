// ============================================================
// SAVANNAZ CORE - LOGS PAGE
// ============================================================
//
// Página principal de acompanhamento dos Logs do Control Room.
//
// Responsabilidade:
// - conectar useLogsData aos componentes visuais;
// - apresentar mensagens de erro;
// - compor cabeçalho e painel de eventos.
//
// Arquitetura:
//
// Logs
//   │
//   ├── useLogsData
//   │     ├── GET /logs
//   │     ├── loading / erro
//   │     ├── atualização manual
//   │     └── polling de 5 segundos
//   │
//   ├── LogsHeader
//   │
//   └── LogsPanel
//
// Esta página NÃO:
// - executa chamadas HTTP diretamente;
// - cria timers;
// - armazena logs diretamente;
// - classifica níveis de log;
// - renderiza individualmente os registros.
//
// A página funciona somente como camada de composição.
// ============================================================

import LogsHeader
    from "../components/logs/LogsHeader";

import LogsPanel
    from "../components/logs/LogsPanel";

import {
    useLogsData,
} from "../hooks/logs/useLogsData";
import { useMemo, useState } from "react";
import { useInteraction } from "../context/useInteraction";
import { downloadLogsCsv } from "../components/logs/logExport";
import {
    isLogPeriodActive,
    resolveLogPeriod,
    type LogPeriodSelection,
} from "../components/logs/logPeriod";
import { TriangleAlert } from "lucide-react";
import LogsToolbar, {
    type LogCategoryFilter,
    type LogLevelFilter,
} from "../components/logs/LogsToolbar";
import { t } from "../i18n/index.ts";
import { recordedText } from "../i18n/server.ts";


// ============================================================
// PÁGINA DE LOGS
// ============================================================

function Logs() {

    const [query, setQuery] = useState("");

    const [level, setLevel] =
        useState<LogLevelFilter>("all");

    const [category, setCategory] =
        useState<LogCategoryFilter>("all");

    const [component, setComponent] =
        useState("all");

    const [autoRefresh, setAutoRefresh] =
        useState(true);

    const [period, setPeriod] =
        useState<LogPeriodSelection>({
            preset: "recent",
            customStart: "",
            customEnd: "",
        });

    const { notify } = useInteraction();

    // Só o erro de validação é calculado aqui; os limites reais são
    // resolvidos a cada consulta para que presets relativos deslizem.
    const periodError = resolveLogPeriod(period).error;
    // ========================================================
    // DADOS
    // ========================================================

    const {
        logs,
        loading,
        refreshing,
        error,
        lastUpdated,
        total,
        truncated,
        carregarLogs,
    } = useLogsData(autoRefresh, {
        level: level === "all" ? undefined : level,
        period,
    });


    const availableComponents = useMemo(() => {
        return Array.from(
            new Set(
                logs
                    .map((log) => log.component)
                    .filter(
                        (value): value is string =>
                            typeof value === "string" &&
                            value.trim().length > 0
                    )
            )
        ).sort((a, b) =>
            a.localeCompare(
                b,
                "pt-BR",
                {
                    sensitivity: "base",
                }
            )
        );
    }, [logs]);
    const filteredLogs = useMemo(() => {
        const normalizedQuery =
            query
                .trim()
                .toLocaleLowerCase("pt-BR");

        return logs.filter((log) => {
            if (
                level !== "all" &&
                log.level.toUpperCase() !== level
            ) {
                return false;
            }

            if (
                category !== "all" &&
                log.category?.toUpperCase() !== category
            ) {
                return false;
            }

            if (
                component !== "all" &&
                log.component !== component
            ) {
                return false;
            }

            if (!normalizedQuery) {
                return true;
            }

            return [
                log.message,
                recordedText(log.message),
                log.event,
                log.category,
                log.component,
                log.status,
                log.actor_username,
                log.action,
                log.resource_type,
                log.resource_id?.toString(),
                log.resource_name,
                log.request_id,
                log.service,
                log.level,
                log.error_type,
                log.error_message,
                recordedText(log.error_message),
            ]
                .filter(
                    (value): value is string =>
                        typeof value === "string"
                )
                .some((value) =>
                    value
                        .toLocaleLowerCase("pt-BR")
                        .includes(normalizedQuery)
                );
        });
    }, [
        category,
        component,
        level,
        logs,
        query,
    ]);


    const exportarLogs = () => {
        downloadLogsCsv(filteredLogs);
        notify({
            title: t("Exportação concluída"),
            message: truncated
                ? t("{total} registros exportados. O arquivo contém só os mais recentes deste período; escolha um período menor para ver os demais.", { total: filteredLogs.length })
                : t("{total} registros exportados.", { total: filteredLogs.length }),
            tone: truncated ? "warning" : "success",
        });
    };


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div className="logs-page">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <LogsHeader
                onRefresh={
                    carregarLogs
                }
                refreshing={refreshing}
                lastUpdated={lastUpdated}
                hasError={Boolean(error)}
                autoRefresh={autoRefresh}
                exportCount={filteredLogs.length}
                onExport={exportarLogs}
            />


            {/* ==================================================
                ALERTA DE ERRO
                ================================================== */}

            {error && (

                <div className="logs-alert">

                    <TriangleAlert size={18} strokeWidth={1.8} aria-hidden="true" />

                    <span>
                        {error}
                    </span>

                </div>

            )}

            <LogsToolbar
                category={category}
                component={component}
                components={availableComponents}

                onCategoryChange={setCategory}
                onComponentChange={setComponent}
                query={query}
                level={level}
                autoRefresh={autoRefresh}
                period={period}
                periodError={periodError}
                onPeriodChange={setPeriod}
                onQueryChange={setQuery}
                onLevelChange={setLevel}
                onAutoRefreshChange={setAutoRefresh}
            />


            {/* ==================================================
                PAINEL DE LOGS
                ================================================== */}

            <LogsPanel
                logs={
                    filteredLogs
                }
                loading={
                    loading
                }
                error={
                    error
                }
                filtered={
                    Boolean(query.trim()) ||
                    level !== "all" ||
                    category !== "all" ||
                    component !== "all" ||
                    isLogPeriodActive(period)
                }
                total={total}
                truncated={truncated}
            />

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default Logs;
