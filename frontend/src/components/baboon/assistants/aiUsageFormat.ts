// ============================================================
// SAVANNAZ BABOON - USO DE TOKENS E CUSTO - PEÇAS COMUNS
// ============================================================
//
// Usado em IA > Uso e custos e no detalhe de uma execução.
// Regras que a tela não pode quebrar:
// - tokens medidos (vieram do provedor) e estimados (o Lion contou)
//   aparecem separados, nunca somados;
// - chamada sem medida aparece como "sem medida", nunca como 0;
// - chamada sem preço aparece como "sem preço", nunca como custo 0.
// ============================================================

import { intlLocale, t } from "../../../i18n/index.ts";
import type { AIUsageCall, AIUsageCost, AIUsageInputParts, AIUsageKind, AIUsageOrigin, AIUsageTotals } from "../../../types/baboonAssistants";

export const AI_USAGE_KIND_LABELS: Record<AIUsageKind, string> = {
    get conversa() { return t("Resposta"); },
    get reserva() { return t("Resposta pela reserva"); },
    get resumo() { return t("Resumo da conversa"); },
    get conserto_json() { return t("Conserto de JSON"); },
    get embeddings() { return t("Vetores"); },
    get teste_conexao() { return t("Teste de conexão"); },
};

const AI_USAGE_STRATEGY_LABELS: Record<string, string> = {
    get resultado() { return t("Resultado de ferramenta até"); },
    get historico() { return t("Histórico até"); },
};

// "resultado=20000" vira "Resultado de ferramenta até 20.000 caracteres".
export function strategyText(strategy: string): string {
    return strategy.split(";").map((item) => {
        const [key = "", value] = item.split("=");
        const size = Number(value);
        const label = AI_USAGE_STRATEGY_LABELS[key];
        return label && Number.isFinite(size)
            ? `${label} ${t("{size} caracteres", { size: size.toLocaleString(intlLocale()) })}`
            : item;
    }).join("; ");
}

export const AI_USAGE_ORIGIN_LABELS: Record<AIUsageOrigin, string> = {
    get medido() { return t("Medido pelo provedor"); },
    get estimado() { return t("Estimado pelo Lion"); },
    get desconhecido() { return t("Sem medida"); },
};

/** Partes da entrada de uma chamada, na ordem em que aparecem na tela. */
export const AI_USAGE_INPUT_PARTS: { key: keyof AIUsageInputParts; label: string }[] = [
    { key: "rules", get label() { return t("Regras do Lion e Proteções"); } },
    { key: "instructions", get label() { return t("Instruções"); } },
    { key: "tools", get label() { return t("Lista de ferramentas"); } },
    { key: "history", get label() { return t("Histórico da conversa"); } },
    { key: "tool_results", get label() { return t("Resultado das ferramentas"); } },
    { key: "attachments", get label() { return t("Anexos"); } },
    { key: "message", get label() { return t("Sua mensagem"); } },
];

export function formatTokens(value: number | null | undefined): string {
    if (value === null || value === undefined) return t("sem medida");
    return new Intl.NumberFormat(intlLocale()).format(value);
}

/** Valor decimal vindo do servidor como texto. Moeda fora do padrão ISO mostra o código ao lado. */
export function formatCost(amount: string, currency: string): string {
    const value = Number(amount);
    if (!Number.isFinite(value)) return `${currency} ${amount}`;
    try {
        return new Intl.NumberFormat(intlLocale(), { style: "currency", currency, minimumFractionDigits: 2, maximumFractionDigits: 6 }).format(value);
    } catch {
        return `${currency} ${new Intl.NumberFormat(intlLocale(), { maximumFractionDigits: 6 }).format(value)}`;
    }
}

export function formatCosts(costs: AIUsageCost[]): string {
    return costs.map((cost) => formatCost(cost.amount, cost.currency)).join(" + ");
}

/** Custo de uma chamada ou, sem custo, o motivo que o servidor guardou. */
export function callCostText(call: AIUsageCall): string {
    if (call.cost !== null && call.currency) return formatCost(call.cost, call.currency);
    const model = call.model_used ?? call.model_requested;
    if (call.no_cost_reason === "tokens_desconhecidos") return t("Sem custo: o provedor não informou todos os tokens");
    if (call.no_cost_reason === "modelo_sem_preco" && model) return t("Sem preço para {model} na hora da chamada", { model });
    if (call.no_cost_reason === "parte_sem_preco" && model) return t("Sem preço completo para {model}: falta entrada, saída ou cache", { model });
    return t("Sem preço");
}

/** Texto do custo: soma por moeda e, se houver, quantas chamadas ficaram sem preço. */
export function costText(totals: AIUsageTotals): string {
    if (totals.costs.length === 0) return totals.calls === 0 ? "—" : t("Sem preço");
    const total = formatCosts(totals.costs);
    if (totals.calls_without_cost === 0) return total;
    return t("{total} ({n} sem preço)", { total, n: totals.calls_without_cost });
}
