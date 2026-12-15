// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "AUDITORIA"
// ============================================================
//
// Somente Assistants:audit. Perguntas, downloads, publicações,
// versões de fonte e mudanças de provedor. O texto das perguntas
// e das respostas não aparece aqui; todo conteúdo é texto simples.
// ============================================================

import { ChevronLeft, ChevronRight, RefreshCw, ScrollText } from "lucide-react";
import { useCallback, useState } from "react";

import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { ASSISTANT_AUDIT_EVENT_LABELS, ASSISTANT_AUDIT_OUTCOME_LABELS, formatAssistantDate } from "./assistantFormat";

const PAGE_SIZE = 50;

export default function AssistantAuditPanel() {
    const [event, setEvent] = useState("");
    const [offset, setOffset] = useState(0);
    const load = useCallback(
        (signal: AbortSignal) => baboonAssistantsApi.listAudit({ limit: PAGE_SIZE, offset, event }, signal),
        [offset, event],
    );
    const page = useMcpResource(load, { enabled: true, errorMessage: "Não foi possível carregar a auditoria." });
    const items = page.data?.items ?? [];
    const total = page.data?.total ?? 0;
    const firstItem = total === 0 ? 0 : offset + 1;
    const lastItem = Math.min(offset + PAGE_SIZE, total);

    return (
        <section className="mcp-panel" aria-labelledby="assistant-audit-title">
            <PanelHeader
                titleId="assistant-audit-title"
                title="Auditoria dos Assistentes"
                description="Quem perguntou, baixou, publicou ou alterou o quê. O texto das conversas não aparece aqui."
                icon={<ScrollText size={18} strokeWidth={1.8} />}
                actions={(
                    <Button variant="ghost" size="sm" onClick={() => void page.reload()} busy={page.loading} loadingLabel="Atualizando">
                        <RefreshCw size={15} aria-hidden="true" />Atualizar
                    </Button>
                )}
            />

            <div className="mcp-audit-filters">
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-audit-event">Evento</label>
                    <PremiumSelect
                        id="assistant-audit-event"
                        aria-label="Evento"
                        value={event}
                        onChange={(change) => { setEvent(change.target.value); setOffset(0); }}
                    >
                        <option value="">Todos os eventos</option>
                        {Object.entries(ASSISTANT_AUDIT_EVENT_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                        ))}
                    </PremiumSelect>
                </div>
            </div>

            {page.error && (
                <FeedbackBanner
                    tone="error"
                    title="Auditoria desatualizada"
                    message={page.error}
                    action={{ label: "Tentar de novo", onClick: page.reload, busy: page.loading }}
                />
            )}

            {!page.loading && !page.error && items.length === 0 ? (
                <EmptyState compact icon={<ScrollText size={20} strokeWidth={1.8} />} title="Nenhum evento" description="Nada foi registrado com este filtro." />
            ) : (
                <ol className="mcp-audit-list" aria-busy={page.loading}>
                    {items.map((item) => (
                        <li key={item.id} className="mcp-audit-row">
                            <div className="mcp-audit-row__head">
                                <strong>{ASSISTANT_AUDIT_EVENT_LABELS[item.event] ?? item.event}</strong>
                                <span className={`mcp-status mcp-status--${item.outcome === "error" || item.outcome === "denied" ? "revoked" : "active"}`}>
                                    {ASSISTANT_AUDIT_OUTCOME_LABELS[item.outcome] ?? item.outcome}
                                </span>
                                <time dateTime={item.created_at}>{formatAssistantDate(item.created_at)}</time>
                            </div>
                            <dl className="mcp-audit-row__facts">
                                <div><dt>Quem</dt><dd>{item.actor_username ?? "—"}</dd></div>
                                {item.assistant_id !== null && (
                                    <div><dt>Assistente</dt><dd>{item.assistant_name ?? `#${item.assistant_id} (excluído)`}</dd></div>
                                )}
                                {item.source_id !== null && (
                                    <div><dt>Fonte</dt><dd>{item.source_name ?? `#${item.source_id} (excluída)`}</dd></div>
                                )}
                                {item.detail && <div><dt>Detalhe</dt><dd>{item.detail}</dd></div>}
                                {item.client_ip && <div><dt>IP</dt><dd>{item.client_ip}</dd></div>}
                            </dl>
                        </li>
                    ))}
                </ol>
            )}

            {total > 0 && (
                <nav className="mcp-pagination" aria-label="Páginas da auditoria dos Assistentes">
                    <span>{`${firstItem}–${lastItem} de ${total}`}</span>
                    <Button variant="ghost" size="sm" disabled={offset === 0 || page.loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
                        <ChevronLeft size={15} aria-hidden="true" />Anterior
                    </Button>
                    <Button variant="ghost" size="sm" disabled={lastItem >= total || page.loading} onClick={() => setOffset(offset + PAGE_SIZE)}>
                        Próxima<ChevronRight size={15} aria-hidden="true" />
                    </Button>
                </nav>
            )}
        </section>
    );
}
