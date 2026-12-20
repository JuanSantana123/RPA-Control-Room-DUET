// ============================================================
// SAVANNAZ BABOON - MCP - ABA "AUDITORIA"
// ============================================================
//
// Somente MCP:audit. Lista quem fez o quê no MCP, com filtros
// por evento e, para quem administra o MCP, por ferramenta. Todo conteúdo vindo da API é exibido
// como texto simples.
// ============================================================

import { ChevronLeft, ChevronRight, RefreshCw, ScrollText } from "lucide-react";

import { MCP_AUDIT_PAGE_SIZE, useMcpAudit } from "../../hooks/baboon/useMcpAudit";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import PanelHeader from "../ui/PanelHeader";
import PremiumSelect from "../ui/PremiumSelect";
import { AUDIT_EVENT_LABELS, formatMcpDate } from "./mcpFormat";
import { t } from "../../i18n/index.ts";
import { serverText } from "../../i18n/server.ts";

const OUTCOME_LABELS: Record<string, string> = {
    get allowed() { return t("Permitido"); },
    get denied() { return t("Negado"); },
    get error() { return t("Erro"); },
};

export default function McpAuditPanel({ toolNames }: { toolNames: string[] }) {
    const { page, filters, setFilters, offset, setOffset } = useMcpAudit({ enabled: true });
    const items = page.data?.items ?? [];
    const total = page.data?.total ?? 0;
    const firstItem = total === 0 ? 0 : offset + 1;
    const lastItem = Math.min(offset + MCP_AUDIT_PAGE_SIZE, total);

    return (
        <section className="mcp-panel" aria-labelledby="mcp-audit-title">
            <PanelHeader
                titleId="mcp-audit-title"
                title={t("Auditoria do MCP")}
                description={t("Tokens criados e revogados, e mudanças de configuração e de ferramentas.")}
                icon={<ScrollText size={18} strokeWidth={1.8} />}
                actions={(
                    <Button variant="ghost" size="sm" onClick={() => void page.reload()} busy={page.loading} loadingLabel={t("Atualizando")}>
                        <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                    </Button>
                )}
            />

            <div className="mcp-audit-filters">
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="mcp-audit-event">{t("Evento")}</label>
                    <PremiumSelect
                        id="mcp-audit-event"
                        value={filters.event}
                        onChange={(event) => setFilters({ ...filters, event: event.target.value })}
                    >
                        <option value="">{t("Todos os eventos")}</option>
                        {Object.entries(AUDIT_EVENT_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                        ))}
                    </PremiumSelect>
                </div>
                {toolNames.length > 0 && (
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="mcp-audit-tool">{t("Ferramenta")}</label>
                    <PremiumSelect
                        id="mcp-audit-tool"
                        value={filters.toolName}
                        onChange={(event) => setFilters({ ...filters, toolName: event.target.value })}
                    >
                        <option value="">{t("Todas as ferramentas")}</option>
                        {toolNames.map((name) => (
                            <option key={name} value={name}>{name}</option>
                        ))}
                    </PremiumSelect>
                </div>
                )}
            </div>

            {page.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Auditoria desatualizada")}
                    message={page.error}
                    action={{ label: t("Tentar de novo"), onClick: page.reload, busy: page.loading }}
                />
            )}

            {!page.loading && !page.error && items.length === 0 ? (
                <EmptyState
                    compact
                    icon={<ScrollText size={20} strokeWidth={1.8} />}
                    title={t("Nenhum evento")}
                    description={t("Nada foi registrado com estes filtros.")}
                />
            ) : (
                <ol className="mcp-audit-list" aria-busy={page.loading}>
                    {items.map((item) => (
                        <li key={item.id} className="mcp-audit-row">
                            <div className="mcp-audit-row__head">
                                <strong>{AUDIT_EVENT_LABELS[item.event] ?? item.event}</strong>
                                <span className={`mcp-status mcp-status--${item.outcome === "allowed" ? "active" : "revoked"}`}>
                                    {OUTCOME_LABELS[item.outcome] ?? item.outcome}
                                </span>
                                <time dateTime={item.created_at}>{formatMcpDate(item.created_at)}</time>
                            </div>
                            <dl className="mcp-audit-row__facts">
                                <div><dt>{t("Quem")}</dt><dd>{item.actor_username ?? "—"}</dd></div>
                                {item.tool_name && <div><dt>{t("Ferramenta")}</dt><dd><code>{item.tool_name}</code></dd></div>}
                                {item.token_prefix && <div><dt>{t("Token")}</dt><dd><code>{`${item.token_prefix}…`}</code></dd></div>}
                                {item.detail && <div><dt>{t("Detalhe")}</dt><dd>{serverText(item.detail)}</dd></div>}
                                {item.reason && <div><dt>{t("Motivo")}</dt><dd>{item.reason}</dd></div>}
                                {item.client_ip && <div><dt>{t("IP")}</dt><dd>{item.client_ip}</dd></div>}
                            </dl>
                        </li>
                    ))}
                </ol>
            )}

            {total > 0 && (
                <nav className="mcp-pagination" aria-label={t("Páginas da auditoria")}>
                    <span>{t("{firstItem}–{lastItem} de {total}", { firstItem, lastItem, total })}</span>
                    <Button
                        variant="ghost"
                        size="sm"
                        disabled={offset === 0 || page.loading}
                        onClick={() => setOffset(Math.max(0, offset - MCP_AUDIT_PAGE_SIZE))}
                    >
                        <ChevronLeft size={15} aria-hidden="true" />{t("Anterior")}
                    </Button>
                    <Button
                        variant="ghost"
                        size="sm"
                        disabled={lastItem >= total || page.loading}
                        onClick={() => setOffset(offset + MCP_AUDIT_PAGE_SIZE)}
                    >
                        {t("Próxima")}<ChevronRight size={15} aria-hidden="true" />
                    </Button>
                </nav>
            )}
        </section>
    );
}
