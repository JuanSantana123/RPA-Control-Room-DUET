// ============================================================
// SAVANNAZ BABOON - EXECUÇÕES - USO DE TOKENS DE UMA EXECUÇÃO
// ============================================================
//
// Cada chamada à IA feita na execução: tipo, modelo pedido e
// usado, de onde veio o número (medido, estimado ou sem medida)
// e o custo. O custo só aparece para quem pode ver os Provedores
// de IA (cost_visible vem do servidor).
//
// "Para onde foi a entrada" divide a entrada da chamada por parte. A
// divisão é estimada pelo Lion; a soma é a entrada da própria chamada.
// ============================================================

import { Coins } from "lucide-react";

import { t } from "../../../i18n/index.ts";
import type { AIRunUsage } from "../../../types/baboonAssistants";
import AIUsageTotalsFacts from "./AIUsageTotalsFacts";
import { AI_USAGE_INPUT_PARTS, AI_USAGE_KIND_LABELS, AI_USAGE_ORIGIN_LABELS, callCostText, formatTokens, strategyText } from "./aiUsageFormat";

interface Props {
    runId: number;
    usage: AIRunUsage;
}

export default function AssistantRunUsage({ runId, usage }: Props) {
    if (usage.calls.length === 0) return null;
    const missingPrice = usage.cost_visible
        && usage.calls.some((call) => call.no_cost_reason === "modelo_sem_preco" || call.no_cost_reason === "parte_sem_preco");
    return (
        <section className="assistant-run-usage" aria-label={t("Uso de tokens da execução #{id}", { id: runId })}>
            <h4 className="assistant-run-usage__title"><Coins size={14} aria-hidden="true" />{t("Uso de tokens")}</h4>
            <AIUsageTotalsFacts totals={usage.totals} showCost={usage.cost_visible} />
            <ol className="assistant-run-steps__list" aria-label={t("Chamadas à IA da execução #{id}", { id: runId })}>
                {usage.calls.map((call) => {
                    const parts = call.input_parts;
                    const switched = call.model_used && call.model_requested && call.model_used !== call.model_requested;
                    return (
                        <li key={call.id} className="assistant-run-step">
                            <div className="assistant-run-step__head">
                                <strong>{AI_USAGE_KIND_LABELS[call.kind] ?? call.kind}</strong>
                                <span className="assistant-run-step__name">{call.provider_name ?? t("Provedor excluído")}</span>
                                <span className={`mcp-status mcp-status--${call.origin === "medido" ? "active" : call.origin === "estimado" ? "off" : "warning"}`}>
                                    {AI_USAGE_ORIGIN_LABELS[call.origin] ?? call.origin}
                                </span>
                            </div>
                            <dl className="mcp-audit-row__facts">
                                <div><dt>{t("Modelo")}</dt><dd><code>{call.model_used ?? call.model_requested ?? t("não informado")}</code></dd></div>
                                {switched && <div><dt>{t("Modelo pedido")}</dt><dd><code>{call.model_requested}</code></dd></div>}
                                {call.attempt !== null && <div><dt>{t("Tentativa")}</dt><dd>{call.attempt}</dd></div>}
                                <div><dt>{t("Entrada")}</dt><dd>{formatTokens(call.input_tokens)}</dd></div>
                                <div><dt>{t("Saída")}</dt><dd>{formatTokens(call.output_tokens)}</dd></div>
                                {(call.cache_read_tokens ?? 0) > 0 && <div><dt>{t("Lidos do cache")}</dt><dd>{formatTokens(call.cache_read_tokens)}</dd></div>}
                                {(call.cache_write_tokens ?? 0) > 0 && <div><dt>{t("Gravados no cache")}</dt><dd>{formatTokens(call.cache_write_tokens)}</dd></div>}
                                {(call.reasoning_tokens ?? 0) > 0 && <div><dt>{t("Raciocínio")}</dt><dd>{formatTokens(call.reasoning_tokens)}</dd></div>}
                                {call.strategy && <div><dt>{t("Otimização ligada")}</dt><dd>{strategyText(call.strategy)}</dd></div>}
                                {usage.cost_visible && (
                                    <div><dt>{t("Custo estimado")}</dt><dd>{callCostText(call)}</dd></div>
                                )}
                            </dl>
                            {parts && (
                                <div className="assistant-run-usage__parts">
                                    <p>{t("Para onde foi a entrada (estimado)")}</p>
                                    <dl className="mcp-audit-row__facts">
                                        {AI_USAGE_INPUT_PARTS.filter((part) => parts[part.key] > 0).map((part) => (
                                            <div key={part.key}><dt>{part.label}</dt><dd>{formatTokens(parts[part.key])}</dd></div>
                                        ))}
                                    </dl>
                                </div>
                            )}
                        </li>
                    );
                })}
            </ol>
            {missingPrice && (
                <p className="assistant-run-usage__note">{t("Um preço cadastrado agora vale para as próximas chamadas; o custo destas não muda.")}</p>
            )}
        </section>
    );
}
