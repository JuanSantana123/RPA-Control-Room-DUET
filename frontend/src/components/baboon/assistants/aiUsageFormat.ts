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
import type { AIUsageCost, AIUsageKind, AIUsageOrigin, AIUsageTotals } from "../../../types/baboonAssistants";

export const AI_USAGE_KIND_LABELS: Record<AIUsageKind, string> = {
    get conversa() { return t("Resposta"); },
    get reserva() { return t("Resposta pela reserva"); },
    get resumo() { return t("Resumo da conversa"); },
    get conserto_json() { return t("Conserto de JSON"); },
    get embeddings() { return t("Vetores"); },
    get teste_conexao() { return t("Teste de conexão"); },
};

export const AI_USAGE_ORIGIN_LABELS: Record<AIUsageOrigin, string> = {
    get medido() { return t("Medido pelo provedor"); },
    get estimado() { return t("Estimado pelo Lion"); },
    get desconhecido() { return t("Sem medida"); },
};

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

/** Texto do custo: soma por moeda e, se houver, quantas chamadas ficaram sem preço. */
export function costText(totals: AIUsageTotals): string {
    if (totals.costs.length === 0) return totals.calls === 0 ? "—" : t("Sem preço");
    const total = formatCosts(totals.costs);
    if (totals.calls_without_cost === 0) return total;
    return t("{total} ({n} sem preço)", { total, n: totals.calls_without_cost });
}
