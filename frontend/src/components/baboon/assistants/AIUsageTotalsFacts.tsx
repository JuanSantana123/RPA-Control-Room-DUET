// Fatos de um total de uso de IA (chamadas, tokens e custo).
// As regras de exibição estão em aiUsageFormat.ts.

import { t } from "../../../i18n/index.ts";
import type { AIUsageTokens, AIUsageTotals } from "../../../types/baboonAssistants";
import { costText, formatTokens } from "./aiUsageFormat";

function hasTokens(tokens: AIUsageTokens): boolean {
    return tokens.calls > 0;
}

function tokenLine(tokens: AIUsageTokens): string {
    const parts = [
        t("{n} de entrada", { n: formatTokens(tokens.input_tokens) }),
        t("{n} de saída", { n: formatTokens(tokens.output_tokens) }),
    ];
    if (tokens.cache_read_tokens > 0) parts.push(t("{n} lidos do cache", { n: formatTokens(tokens.cache_read_tokens) }));
    if (tokens.cache_write_tokens > 0) parts.push(t("{n} gravados no cache", { n: formatTokens(tokens.cache_write_tokens) }));
    if (tokens.reasoning_tokens > 0) parts.push(t("{n} de raciocínio", { n: formatTokens(tokens.reasoning_tokens) }));
    return parts.join(" · ");
}

interface TotalsFactsProps {
    totals: AIUsageTotals;
    showCost: boolean;
}

/** Fatos de um total: chamadas, tokens medidos, estimados, sem medida e custo. */
export default function AIUsageTotalsFacts({ totals, showCost }: TotalsFactsProps) {
    return (
        <dl className="mcp-audit-row__facts ai-usage-facts">
            <div><dt>{t("Chamadas à IA")}</dt><dd>{formatTokens(totals.calls)}</dd></div>
            {hasTokens(totals.measured) && (
                <div><dt>{t("Tokens medidos")}</dt><dd>{tokenLine(totals.measured)}</dd></div>
            )}
            {hasTokens(totals.estimated) && (
                <div><dt>{t("Tokens estimados")}</dt><dd>{tokenLine(totals.estimated)}</dd></div>
            )}
            {totals.unknown_calls > 0 && (
                <div><dt>{t("Sem medida")}</dt><dd>{totals.unknown_calls === 1 ? t("1 chamada") : t("{n} chamadas", { n: totals.unknown_calls })}</dd></div>
            )}
            {showCost && <div><dt>{t("Custo estimado")}</dt><dd>{costText(totals)}</dd></div>}
        </dl>
    );
}
