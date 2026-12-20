// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "AUDITORIA"
// ============================================================
//
// Somente Assistants:audit. Perguntas, downloads, publicações,
// versões de fonte e mudanças de provedor. O texto das perguntas
// e das respostas não aparece aqui; todo conteúdo é texto simples.
//
// Filtros (período, agente, pessoa, resultado, evento) valem só
// depois de "Filtrar"; o CSV usa os mesmos filtros aplicados.
// ============================================================

import { ChevronLeft, ChevronRight, Download, Filter, RefreshCw, ScrollText } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi, type AssistantAuditFilters } from "../../../services/baboonAssistantsApi";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { downloadBlob } from "../../../utils/browserDownload";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import {
    ASSISTANT_AUDIT_BAD_OUTCOMES,
    ASSISTANT_AUDIT_EVENT_LABELS,
    ASSISTANT_AUDIT_OUTCOME_LABELS,
    formatAssistantDate,
    formatDuration,
} from "./assistantFormat";
import { AgentHeaderActions } from "./agentUi";
import { t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const PAGE_SIZE = 50;

interface AuditDraft {
    from: string;
    to: string;
    assistantId: string;
    actor: string;
    outcome: string;
    event: string;
}

const EMPTY_DRAFT: AuditDraft = { from: "", to: "", assistantId: "", actor: "", outcome: "", event: "" };

// "AAAA-MM-DD" no horário deste computador -> ISO com fuso.
// O fim do período é o começo do dia seguinte (não incluído).
function startOfDay(value: string, plusDays = 0): string | undefined {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    if (!match) return undefined;
    const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]) + plusDays);
    return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

function toFilters(draft: AuditDraft): AssistantAuditFilters {
    return {
        start: startOfDay(draft.from),
        end: startOfDay(draft.to, 1),
        assistant_id: draft.assistantId ? Number(draft.assistantId) : undefined,
        actor: draft.actor.trim() || undefined,
        outcome: draft.outcome || undefined,
        event: draft.event || undefined,
    };
}

// showDuration: só com a chave "Telas novas de Agentes" ligada.
export default function AssistantAuditPanel({ showDuration = false }: { showDuration?: boolean }) {
    const { notify } = useInteraction();
    const [draft, setDraft] = useState<AuditDraft>(EMPTY_DRAFT);
    const [applied, setApplied] = useState<AuditDraft>(EMPTY_DRAFT);
    const [offset, setOffset] = useState(0);
    const [exporting, setExporting] = useState(false);

    const load = useCallback(
        (signal: AbortSignal) => baboonAssistantsApi.listAudit({ limit: PAGE_SIZE, offset, ...toFilters(applied) }, signal),
        [offset, applied],
    );
    const page = useMcpResource(load, { enabled: true, errorMessage: t("Não foi possível carregar a auditoria.") });
    const agents = useMcpResource(baboonAssistantsApi.listAuditAssistants, {
        enabled: true,
        errorMessage: t("Não foi possível carregar a lista de agentes do filtro."),
    });
    const items = page.data?.items ?? [];
    const total = page.data?.total ?? 0;
    const firstItem = total === 0 ? 0 : offset + 1;
    const lastItem = Math.min(offset + PAGE_SIZE, total);

    const periodError = draft.from && draft.to && draft.from > draft.to ? t("A data final vem antes da inicial.") : "";
    const changed = JSON.stringify(draft) !== JSON.stringify(applied);
    const hasFilters = JSON.stringify(applied) !== JSON.stringify(EMPTY_DRAFT);

    const set = (field: keyof AuditDraft) => (value: string) => setDraft((current) => ({ ...current, [field]: value }));

    const applyFilters = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (periodError) return;
        setApplied(draft);
        setOffset(0);
    };

    const clearFilters = () => {
        setDraft(EMPTY_DRAFT);
        setApplied(EMPTY_DRAFT);
        setOffset(0);
    };

    const exportCsv = async () => {
        setExporting(true);
        try {
            const file = await baboonAssistantsApi.exportAudit(toFilters(applied));
            downloadBlob(file.blob, file.name);
            notify({ title: t("CSV baixado"), message: t("A exportação também ficou registrada na auditoria."), tone: "success" });
        } catch (err) {
            notify({ title: t("CSV não baixado"), message: getApiErrorMessage(err, t("Tente de novo.")), tone: "danger" });
        } finally {
            setExporting(false);
        }
    };

    return (
        <section className="agent-page-section agent-log-page" aria-label={t("Auditoria dos Agentes")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" onClick={() => void page.reload()} busy={page.loading} loadingLabel={t("Atualizando")}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
                <Button variant="primary" size="sm" onClick={() => void exportCsv()} busy={exporting} loadingLabel={t("Exportando")} disabled={total === 0 || changed}>
                    <Download size={15} aria-hidden="true" />{t("Exportar CSV")}
                </Button>
            </AgentHeaderActions>

            <form className="mcp-audit-filters agent-log-filters" aria-label={t("Filtros da auditoria")} onSubmit={applyFilters}>
                <TextField
                    id="assistant-audit-from"
                    label="De"
                    type="date"
                    value={draft.from}
                    max={draft.to || undefined}
                    onChange={(change) => set("from")(change.target.value)}
                />
                <TextField
                    id="assistant-audit-to"
                    label={t("Até (dia incluído)")}
                    type="date"
                    value={draft.to}
                    min={draft.from || undefined}
                    error={periodError || undefined}
                    onChange={(change) => set("to")(change.target.value)}
                />
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-audit-agent">{t("Agente")}</label>
                    <PremiumSelect
                        id="assistant-audit-agent"
                        aria-label={t("Agente")}
                        value={draft.assistantId}
                        onChange={(change) => set("assistantId")(change.target.value)}
                    >
                        <option value="">{t("Todos os agentes")}</option>
                        {(agents.data ?? []).map((agent) => (
                            <option key={agent.id} value={String(agent.id)}>{agent.name}</option>
                        ))}
                    </PremiumSelect>
                </div>
                <TextField
                    id="assistant-audit-actor"
                    label={t("Pessoa (parte do login)")}
                    maxLength={150}
                    autoComplete="off"
                    value={draft.actor}
                    onChange={(change) => set("actor")(change.target.value)}
                />
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-audit-outcome">{t("Resultado")}</label>
                    <PremiumSelect
                        id="assistant-audit-outcome"
                        aria-label={t("Resultado")}
                        value={draft.outcome}
                        onChange={(change) => set("outcome")(change.target.value)}
                    >
                        <option value="">{t("Todos os resultados")}</option>
                        {Object.entries(ASSISTANT_AUDIT_OUTCOME_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                        ))}
                    </PremiumSelect>
                </div>
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-audit-event">{t("Evento")}</label>
                    <PremiumSelect
                        id="assistant-audit-event"
                        aria-label={t("Evento")}
                        value={draft.event}
                        onChange={(change) => set("event")(change.target.value)}
                    >
                        <option value="">{t("Todos os eventos")}</option>
                        {Object.entries(ASSISTANT_AUDIT_EVENT_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                        ))}
                    </PremiumSelect>
                </div>
                <div className="mcp-audit-filters__actions">
                    <Button type="submit" variant="primary" size="sm" disabled={Boolean(periodError) || !changed}>
                        <Filter size={15} aria-hidden="true" />{t("Filtrar")}
                    </Button>
                    <Button variant="ghost" size="sm" disabled={!hasFilters && !changed} onClick={clearFilters}>
                        {t("Limpar")}
                    </Button>
                </div>
            </form>
            {changed && !periodError && (
                <p className="mcp-audit-filters__hint" role="status">{t("Filtros mudados. Clique em Filtrar para ver e exportar.")}</p>
            )}

            {agents.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Lista de agentes indisponível")}
                    message={agents.error}
                    action={{ label: t("Tentar de novo"), onClick: agents.reload, busy: agents.loading }}
                />
            )}

            {page.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Auditoria desatualizada")}
                    message={page.error}
                    action={{ label: t("Tentar de novo"), onClick: page.reload, busy: page.loading }}
                />
            )}

            {!page.loading && !page.error && items.length === 0 ? (
                <EmptyState compact icon={<ScrollText size={20} strokeWidth={1.8} />} title={t("Nenhum evento")} description={t("Nada foi registrado com este filtro.")} />
            ) : (
                <ol className="mcp-audit-list" aria-busy={page.loading}>
                    {items.map((item) => (
                        <li key={item.id} className="mcp-audit-row">
                            <div className="mcp-audit-row__head">
                                <strong>{ASSISTANT_AUDIT_EVENT_LABELS[item.event] ?? item.event}</strong>
                                <span className={`mcp-status mcp-status--${ASSISTANT_AUDIT_BAD_OUTCOMES.has(item.outcome) ? "revoked" : "active"}`}>
                                    {ASSISTANT_AUDIT_OUTCOME_LABELS[item.outcome] ?? item.outcome}
                                </span>
                                <time dateTime={item.created_at}>{formatAssistantDate(item.created_at)}</time>
                            </div>
                            <dl className="mcp-audit-row__facts">
                                <div><dt>{t("Quem")}</dt><dd>{item.actor_username ?? "—"}</dd></div>
                                {item.assistant_id !== null && (
                                    <div><dt>{t("Agente")}</dt><dd>{item.assistant_name ?? t("#{assistant_id} (excluído)", { assistant_id: item.assistant_id })}</dd></div>
                                )}
                                {item.source_id !== null && (
                                    <div><dt>{t("Fonte")}</dt><dd>{item.source_name ?? t("#{source_id} (excluída)", { source_id: item.source_id })}</dd></div>
                                )}
                                {item.detail && <div><dt>{t("Detalhe")}</dt><dd>{serverText(item.detail)}</dd></div>}
                                {item.client_ip && <div><dt>{t("IP")}</dt><dd>{item.client_ip}</dd></div>}
                                {showDuration && item.event === "chat.ask" && (
                                    <div><dt>{t("Duração")}</dt><dd>{formatDuration(item.duration_ms)}</dd></div>
                                )}
                            </dl>
                        </li>
                    ))}
                </ol>
            )}

            {total > 0 && (
                <nav className="mcp-pagination" aria-label={t("Páginas da auditoria dos Agentes")}>
                    <span>{t("{firstItem}–{lastItem} de {total}", { firstItem, lastItem, total })}</span>
                    <Button variant="ghost" size="sm" disabled={offset === 0 || page.loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
                        <ChevronLeft size={15} aria-hidden="true" />{t("Anterior")}
                    </Button>
                    <Button variant="ghost" size="sm" disabled={lastItem >= total || page.loading} onClick={() => setOffset(offset + PAGE_SIZE)}>
                        {t("Próxima")}<ChevronRight size={15} aria-hidden="true" />
                    </Button>
                </nav>
            )}
        </section>
    );
}
