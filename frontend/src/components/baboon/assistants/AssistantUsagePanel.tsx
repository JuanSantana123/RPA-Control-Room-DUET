// ============================================================
// SAVANNAZ BABOON - IA > USO E CUSTOS > USO
// ============================================================
//
// Quanto os agentes gastaram de tokens no período, por agente,
// provedor e modelo. Medido e estimado ficam em colunas próprias;
// chamada sem preço aparece como "sem preço", nunca como 0.
// O custo segue o preço vigente na hora de cada chamada: mudar
// um preço depois não muda o que já foi gasto.
// ============================================================

import { BarChart3, RefreshCw } from "lucide-react";
import { useCallback, useState } from "react";

import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { intlLocale, t } from "../../../i18n/index.ts";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AIUsageSummary, AIUsageTokens } from "../../../types/baboonAssistants";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import AIUsageTotalsFacts from "./AIUsageTotalsFacts";
import { costText, formatTokens } from "./aiUsageFormat";

const PERIODS = [1, 7, 30, 90, 365];

function periodLabel(days: number): string {
    return days === 1 ? t("Últimas 24 horas") : t("Últimos {n} dias", { n: days });
}

function tokensCell(tokens: AIUsageTokens): string {
    if (tokens.calls === 0) return "—";
    return t("{input} / {output}", { input: formatTokens(tokens.input_tokens), output: formatTokens(tokens.output_tokens) });
}

export default function AssistantUsagePanel() {
    const [days, setDays] = useState(30);
    const load = useCallback((signal: AbortSignal) => baboonAssistantsApi.aiUsageSummary(days, signal), [days]);
    const summary = useMcpResource<AIUsageSummary>(load, {
        enabled: true,
        errorMessage: t("Não foi possível carregar o uso dos agentes."),
    });
    const data = summary.data;
    const dateFormat = new Intl.DateTimeFormat(intlLocale(), { dateStyle: "short", timeStyle: "short" });

    return (
        <section className="agent-page-section ai-usage" aria-label={t("Uso dos agentes")}>
            <PanelHeader
                icon={<BarChart3 size={18} aria-hidden="true" />}
                title={t("Uso de tokens")}
                description={data ? t("De {start} até {end}.", { start: dateFormat.format(new Date(data.start)), end: dateFormat.format(new Date(data.end)) }) : undefined}
                actions={(
                    <div className="ai-usage__toolbar">
                        <PremiumSelect
                            id="ai-usage-period"
                            aria-label={t("Período")}
                            value={String(days)}
                            onChange={(event) => setDays(Number(event.target.value))}
                        >
                            {PERIODS.map((value) => <option key={value} value={value}>{periodLabel(value)}</option>)}
                        </PremiumSelect>
                        <Button variant="secondary" busy={summary.loading} loadingLabel={t("Atualizando")} onClick={() => void summary.reload()}>
                            <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                        </Button>
                    </div>
                )}
            />
            <p className="agent-page-lead">
                {t("Medido é o número que o provedor devolveu. Estimado é a conta do Lion quando o provedor não mandou. Os dois nunca se somam.")}
            </p>
            {summary.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Uso desatualizado")}
                    message={summary.error}
                    action={{ label: t("Tentar de novo"), onClick: summary.reload, busy: summary.loading }}
                />
            )}
            {data && <AIUsageTotalsFacts totals={data.totals} showCost />}
            {data && data.groups.length === 0 ? (
                <EmptyState
                    compact
                    icon={<BarChart3 size={20} strokeWidth={1.8} />}
                    title={t("Nenhuma chamada à IA")}
                    description={t("Nenhum agente chamou uma IA neste período.")}
                />
            ) : data && (
                <div className="ai-usage-table-wrapper">
                    <table className="ai-usage-table" aria-busy={summary.loading}>
                        <caption className="sr-only">{t("Uso por agente, provedor e modelo")}</caption>
                        <thead>
                            <tr>
                                <th scope="col">{t("Agente")}</th>
                                <th scope="col">{t("Provedor e modelo")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Chamadas")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Medidos (entrada / saída)")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Estimados (entrada / saída)")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Sem medida")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Custo estimado")}</th>
                            </tr>
                        </thead>
                        <tbody>
                            {data.groups.map((group) => (
                                <tr key={`${group.assistant_id ?? "x"}-${group.provider_name ?? ""}-${group.model ?? ""}`}>
                                    <td>{group.assistant_name ?? (group.assistant_id === null ? t("Sem agente") : t("#{assistant_id} (excluído)", { assistant_id: group.assistant_id }))}</td>
                                    <td>
                                        <span className="ai-usage-table__provider">{group.provider_name ?? t("Provedor excluído")}</span>
                                        <code>{group.model ?? t("modelo não informado")}</code>
                                    </td>
                                    <td className="ai-usage-table__number">{formatTokens(group.totals.calls)}</td>
                                    <td className="ai-usage-table__number">{tokensCell(group.totals.measured)}</td>
                                    <td className="ai-usage-table__number">{tokensCell(group.totals.estimated)}</td>
                                    <td className="ai-usage-table__number">{group.totals.unknown_calls > 0 ? formatTokens(group.totals.unknown_calls) : "—"}</td>
                                    <td className="ai-usage-table__number">{costText(group.totals)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </section>
    );
}
