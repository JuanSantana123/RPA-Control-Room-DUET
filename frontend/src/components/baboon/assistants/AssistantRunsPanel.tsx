// ============================================================
// SAVANNAZ BABOON - AGENTES - ABA "EXECUÇÕES"
// ============================================================
//
// Cada pergunta a um agente vira uma execução: estado, etapas
// (IA, funções de fonte, Conhecimento, aprovação) e a máquina de
// cada tentativa. O texto da pergunta e da resposta não aparece.
//
// - Quem não gerencia nem audita vê só as próprias execuções
//   (o servidor filtra; a tela não decide isso).
// - "Cancelar" só aparece quando a API diz can_cancel.
// - Enquanto houver execução em andamento a lista é relida sem
//   sobrepor leituras; falha mantém a última lista e mostra
//   "Tentar de novo".
// ============================================================

import { Activity, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Filter, RefreshCw, Square } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { usePollingTask } from "../../../hooks/async/usePollingTask";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi, type AssistantRunFilters } from "../../../services/baboonAssistantsApi";
import type { AssistantRunDetail, AssistantRunItem, AssistantRunStatus } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import {
    ASSISTANT_RUN_ACTIVE,
    ASSISTANT_RUN_STATUS_LABELS,
    ASSISTANT_RUN_STEP_KIND_LABELS,
    ASSISTANT_RUN_STEP_STATUS_LABELS,
    formatAssistantDate,
    formatDuration,
    runStatusTone,
} from "./assistantFormat";
import { AgentHeaderActions } from "./agentUi";
import AssistantRunUsage from "./AssistantRunUsage";
import SourceErrorDetails from "./SourceErrorDetails";
import { t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const PAGE_SIZE = 50;
const POLL_MS = 3000;

interface RunDraft {
    from: string;
    to: string;
    assistantId: string;
    status: string;
}

const EMPTY_DRAFT: RunDraft = { from: "", to: "", assistantId: "", status: "" };

interface AgentOption {
    id: number;
    name: string;
}

// "AAAA-MM-DD" no horário deste computador -> ISO com fuso.
// O fim do período é o começo do dia seguinte (não incluído).
function startOfDay(value: string, plusDays = 0): string | undefined {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    if (!match) return undefined;
    const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]) + plusDays);
    return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

function toFilters(draft: RunDraft): AssistantRunFilters {
    return {
        start: startOfDay(draft.from),
        end: startOfDay(draft.to, 1),
        assistant_id: draft.assistantId ? Number(draft.assistantId) : undefined,
        status: (draft.status || undefined) as AssistantRunStatus | undefined,
    };
}

interface Props {
    canAudit: boolean;
    canEdit: boolean;
    canManage: boolean;
    canUse: boolean;
}

export default function AssistantRunsPanel({ canAudit, canEdit, canManage, canUse }: Props) {
    const { confirm, notify } = useInteraction();
    const [draft, setDraft] = useState<RunDraft>(EMPTY_DRAFT);
    const [applied, setApplied] = useState<RunDraft>(EMPTY_DRAFT);
    const [offset, setOffset] = useState(0);
    const [openId, setOpenId] = useState<number | null>(null);
    const [pollError, setPollError] = useState("");
    const [canceling, setCanceling] = useState<number | null>(null);

    const load = useCallback(
        (signal: AbortSignal) => baboonAssistantsApi.listRuns({ limit: PAGE_SIZE, offset, ...toFilters(applied) }, signal),
        [offset, applied],
    );
    const page = useMcpResource(load, { enabled: true, errorMessage: t("Não foi possível carregar as execuções.") });

    // Lista do filtro "Agente" pela leitura que a permissão permite.
    const loadAgents = useCallback(async (signal: AbortSignal): Promise<AgentOption[]> => {
        if (canAudit) return baboonAssistantsApi.listAuditAssistants(signal);
        if (canEdit) return (await baboonAssistantsApi.listAssistants(signal)).map(({ id, name }) => ({ id, name }));
        if (canUse) return (await baboonAssistantsApi.listAvailable(signal)).map(({ id, name }) => ({ id, name }));
        return [];
    }, [canAudit, canEdit, canUse]);
    const agents = useMcpResource(loadAgents, {
        enabled: true,
        errorMessage: t("Não foi possível carregar a lista de agentes do filtro."),
    });

    const loadDetail = useCallback(
        (signal: AbortSignal) => (openId === null ? Promise.resolve(null) : baboonAssistantsApi.getRun(openId, signal)),
        [openId],
    );
    const detail = useMcpResource<AssistantRunDetail | null>(loadDetail, {
        enabled: openId !== null,
        errorMessage: t("Não foi possível carregar as etapas."),
    });

    const items = page.data?.items ?? [];
    const total = page.data?.total ?? 0;
    const firstItem = total === 0 ? 0 : offset + 1;
    const lastItem = Math.min(offset + PAGE_SIZE, total);
    const anyActive = items.some((item) => ASSISTANT_RUN_ACTIVE.has(item.status));

    usePollingTask(async (signal) => {
        try {
            const fresh = await baboonAssistantsApi.listRuns({ limit: PAGE_SIZE, offset, ...toFilters(applied) }, signal);
            if (signal.aborted) return;
            page.replace(() => fresh);
            if (openId !== null) {
                const open = await baboonAssistantsApi.getRun(openId, signal);
                if (signal.aborted) return;
                detail.replace(() => open);
            }
            setPollError("");
        } catch (err) {
            if (!signal.aborted) setPollError(getApiErrorMessage(err, t("Não foi possível atualizar as execuções.")));
        }
    }, { enabled: anyActive && !page.loading, intervalMs: POLL_MS });

    const periodError = draft.from && draft.to && draft.from > draft.to ? t("A data final vem antes da inicial.") : "";
    const changed = JSON.stringify(draft) !== JSON.stringify(applied);
    const hasFilters = JSON.stringify(applied) !== JSON.stringify(EMPTY_DRAFT);

    const set = (field: keyof RunDraft) => (value: string) => setDraft((current) => ({ ...current, [field]: value }));

    const applyFilters = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (periodError) return;
        setApplied(draft);
        setOffset(0);
        setOpenId(null);
    };

    const clearFilters = () => {
        setDraft(EMPTY_DRAFT);
        setApplied(EMPTY_DRAFT);
        setOffset(0);
        setOpenId(null);
    };

    const refresh = async () => {
        setPollError("");
        await page.reload();
        if (openId !== null) await detail.reload();
    };

    const upsert = (run: AssistantRunItem) => {
        page.replace((current) => current && {
            ...current,
            items: current.items.map((item) => (item.id === run.id ? run : item)),
        });
        detail.replace((current) => (current && current.id === run.id ? { ...current, ...run } : current));
    };

    const cancel = async (run: AssistantRunItem) => {
        const accepted = await confirm({
            title: t("Cancelar esta pergunta?"),
            description: t("O agente para na próxima etapa. Uma ação que já começou numa máquina pode terminar mesmo assim; confira no sistema antes de perguntar de novo."),
            confirmLabel: t("Cancelar pergunta"),
            tone: "danger",
        });
        if (!accepted) return;
        setCanceling(run.id);
        try {
            upsert(await baboonAssistantsApi.cancelRun({ run_id: run.id }));
            notify({ title: t("Cancelamento pedido"), message: t("A execução para na próxima etapa."), tone: "success" });
        } catch (err) {
            notify({ title: t("Não foi possível cancelar"), message: getApiErrorMessage(err, t("Tente de novo.")), tone: "danger" });
            void page.reload();
        } finally {
            setCanceling(null);
        }
    };

    const listError = page.error || pollError;

    return (
        <section className="agent-page-section agent-log-page" aria-label={t("Execuções dos Agentes")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" onClick={() => void refresh()} busy={page.loading} loadingLabel={t("Atualizando")}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
            </AgentHeaderActions>

            <form className="mcp-audit-filters agent-log-filters" aria-label={t("Filtros das execuções")} onSubmit={applyFilters}>
                <TextField
                    id="assistant-runs-from"
                    label="De"
                    type="date"
                    value={draft.from}
                    max={draft.to || undefined}
                    onChange={(change) => set("from")(change.target.value)}
                />
                <TextField
                    id="assistant-runs-to"
                    label={t("Até (dia incluído)")}
                    type="date"
                    value={draft.to}
                    min={draft.from || undefined}
                    error={periodError || undefined}
                    onChange={(change) => set("to")(change.target.value)}
                />
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-runs-agent">{t("Agente")}</label>
                    <PremiumSelect
                        id="assistant-runs-agent"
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
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-runs-status">{t("Estado")}</label>
                    <PremiumSelect
                        id="assistant-runs-status"
                        aria-label={t("Estado")}
                        value={draft.status}
                        onChange={(change) => set("status")(change.target.value)}
                    >
                        <option value="">{t("Todos os estados")}</option>
                        {Object.entries(ASSISTANT_RUN_STATUS_LABELS).map(([value, label]) => (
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
                <p className="mcp-audit-filters__hint" role="status">{t("Filtros mudados. Clique em Filtrar para ver.")}</p>
            )}

            {agents.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Lista de agentes indisponível")}
                    message={agents.error}
                    action={{ label: t("Tentar de novo"), onClick: agents.reload, busy: agents.loading }}
                />
            )}

            {listError && (
                <FeedbackBanner
                    tone="error"
                    title={t("Execuções desatualizadas")}
                    message={listError}
                    action={{ label: t("Tentar de novo"), onClick: () => void refresh(), busy: page.loading }}
                />
            )}

            {!page.loading && !page.error && items.length === 0 ? (
                <EmptyState compact icon={<Activity size={20} strokeWidth={1.8} />} title={t("Nenhuma execução")} description={t("Nenhuma pergunta com este filtro.")} />
            ) : (
                <ol className="mcp-audit-list" aria-busy={page.loading}>
                    {items.map((item) => {
                        const open = openId === item.id;
                        const steps = open && detail.data?.id === item.id ? detail.data.steps : null;
                        const detailId = `assistant-run-steps-${item.id}`;
                        return (
                            <li key={item.id} className="mcp-audit-row">
                                <div className="mcp-audit-row__head">
                                    <strong>{item.assistant_name ?? (item.assistant_id === null ? t("Agente") : t("#{assistant_id} (excluído)", { assistant_id: item.assistant_id }))}</strong>
                                    <span className={`mcp-status mcp-status--${runStatusTone(item.status)}`}>
                                        {ASSISTANT_RUN_STATUS_LABELS[item.status] ?? item.status}
                                    </span>
                                    {item.is_draft && <span className="mcp-status mcp-status--off">{t("Teste do rascunho")}</span>}
                                    {item.cancel_requested && ASSISTANT_RUN_ACTIVE.has(item.status) && (
                                        <span className="mcp-status mcp-status--off">{t("Cancelamento pedido")}</span>
                                    )}
                                    <time dateTime={item.started_at}>{formatAssistantDate(item.started_at)}</time>
                                </div>
                                <dl className="mcp-audit-row__facts">
                                    <div><dt>{t("Número")}</dt><dd>{`#${item.id}`}</dd></div>
                                    <div><dt>{t("Quem")}</dt><dd>{item.user_name ?? "—"}</dd></div>
                                    <div><dt>{t("Duração")}</dt><dd>{formatDuration(item.duration_ms)}</dd></div>
                                    {item.status === "na_fila" && item.queue_devices.length > 0 && (
                                        <div><dt>{t("Esperando")}</dt><dd>{item.queue_devices.join(", ")}</dd></div>
                                    )}
                                    {item.error_message && <div><dt>{t("Motivo")}</dt><dd>{serverText(item.error_message)}</dd></div>}
                                </dl>
                                <div className="assistant-run-row__actions">
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        aria-expanded={open}
                                        aria-controls={detailId}
                                        onClick={() => setOpenId(open ? null : item.id)}
                                    >
                                        {open ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}
                                        {open ? t("Esconder etapas") : t("Ver etapas")}
                                    </Button>
                                    {item.can_cancel && (
                                        <Button
                                            variant="danger"
                                            size="sm"
                                            busy={canceling === item.id}
                                            loadingLabel={t("Cancelando")}
                                            disabled={item.cancel_requested}
                                            onClick={() => void cancel(item)}
                                        >
                                            <Square size={14} aria-hidden="true" />{t("Cancelar")}
                                        </Button>
                                    )}
                                </div>
                                {open && (
                                    <div id={detailId} className="assistant-run-steps">
                                        {detail.error && (
                                            <FeedbackBanner
                                                tone="error"
                                                title={t("Etapas indisponíveis")}
                                                message={detail.error}
                                                action={{ label: t("Tentar de novo"), onClick: detail.reload, busy: detail.loading }}
                                            />
                                        )}
                                        {steps === null && !detail.error && <p className="assistant-run-steps__empty" role="status">{t("Carregando etapas…")}</p>}
                                        {steps !== null && steps.length === 0 && (
                                            <p className="assistant-run-steps__empty">{t("Nenhuma etapa registrada.")}</p>
                                        )}
                                        {steps !== null && steps.length > 0 && (
                                            <ol className="assistant-run-steps__list" aria-label={t("Etapas da execução #{id}", { id: item.id })}>
                                                {steps.map((step) => (
                                                    <li key={step.id} className="assistant-run-step">
                                                        <div className="assistant-run-step__head">
                                                            <strong>{ASSISTANT_RUN_STEP_KIND_LABELS[step.kind] ?? step.kind}</strong>
                                                            {step.name && <span className="assistant-run-step__name">{step.name}</span>}
                                                            <span className={`mcp-status mcp-status--${runStatusTone(step.status)}`}>
                                                                {ASSISTANT_RUN_STEP_STATUS_LABELS[step.status] ?? step.status}
                                                            </span>
                                                        </div>
                                                        <dl className="mcp-audit-row__facts">
                                                            {(step.device_name || step.agent_id) && (
                                                                <div><dt>{t("Máquina")}</dt><dd>{step.device_name ?? step.agent_id}</dd></div>
                                                            )}
                                                            {step.attempt !== null && <div><dt>{t("Tentativa")}</dt><dd>{step.attempt}</dd></div>}
                                                            <div><dt>{t("Duração")}</dt><dd>{formatDuration(step.duration_ms)}</dd></div>
                                                            {step.error_code && <div><dt>{t("Código")}</dt><dd><code>{step.error_code}</code></dd></div>}
                                                        </dl>
                                                        {canManage && step.has_error_detail && <SourceErrorDetails stepId={step.id} />}
                                                    </li>
                                                ))}
                                            </ol>
                                        )}
                                        {open && detail.data?.id === item.id && detail.data.usage && (
                                            <AssistantRunUsage runId={item.id} usage={detail.data.usage} />
                                        )}
                                    </div>
                                )}
                            </li>
                        );
                    })}
                </ol>
            )}

            {total > 0 && (
                <nav className="mcp-pagination" aria-label={t("Páginas das execuções dos Agentes")}>
                    <span>{t("{firstItem}–{lastItem} de {total}", { firstItem, lastItem, total })}</span>
                    <Button variant="ghost" size="sm" disabled={offset === 0 || page.loading} onClick={() => { setOffset(Math.max(0, offset - PAGE_SIZE)); setOpenId(null); }}>
                        <ChevronLeft size={15} aria-hidden="true" />{t("Anterior")}
                    </Button>
                    <Button variant="ghost" size="sm" disabled={lastItem >= total || page.loading} onClick={() => { setOffset(offset + PAGE_SIZE); setOpenId(null); }}>
                        {t("Próxima")}<ChevronRight size={15} aria-hidden="true" />
                    </Button>
                </nav>
            )}
        </section>
    );
}
