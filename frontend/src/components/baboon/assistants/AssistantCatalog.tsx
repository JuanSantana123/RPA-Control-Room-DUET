// ============================================================
// SAVANNAZ BABOON - AGENTES - CATÁLOGO
// ============================================================
//
// Faixa de números, abas com contagem (Todos, Publicados,
// Rascunhos, Favoritos), busca, filtros extras e grade ou lista de
// cartões enxutos. Vale com a chave "Telas novas de Agentes" ligada
// ou desligada; a chave muda só qual editor abre.
//
// Recebe os agentes já filtrados pela pasta escolhida na árvore e
// filtra mais aqui, no navegador. Os números da faixa contam todos
// os agentes que a pessoa vê, de todas as pastas.
//
// Cartão: ícone, situação, nome, descrição, quem responde e chips
// (fontes, bases, máquinas). Rodapé: Testar, Editar e favorito. O
// resto (versões, duplicar, publicar, excluir) fica no menu "...".
// Os botões seguem as permissões que o servidor devolve e ele
// confere tudo de novo.
// ============================================================

import { useId, useMemo, useState } from "react";

import {
    Activity,
    Bot,
    Braces,
    Copy,
    Database,
    FilePen,
    FlaskConical,
    Folder,
    History,
    Library,
    Pencil,
    Send,
    Server,
    ShieldCheck,
    Sparkles,
    Star,
    Trash2,
    Undo2,
    UserRound,
    Zap,
} from "lucide-react";

import type { AssistantAdminItem, FolderItem } from "../../../types/baboonAssistants";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { AgentIcon } from "./agentIcons";
import {
    AgentActionMenu,
    AgentCard,
    AgentCatalogBar,
    AgentChip,
    AgentMetrics,
    type AgentBadge,
    type AgentMenuItem,
    type AgentViewMode,
} from "./agentUi";
import { folderPath, formatFolderPath } from "./assistantFolders";
import { SOURCE_MODE_LABELS, formatAssistantDate, formatDuration, formatRate } from "./assistantFormat";

type TabId = "all" | "published" | "drafts" | "favorites";
type AnswerFilter = "all" | "lion" | "responder";
type SortKey = "name" | "updated" | "runs_today";

function normalize(text: string): string {
    return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function plural(count: number, one: string, many: string): string {
    return `${count} ${count === 1 ? one : many}`;
}

/** Faixa de números do topo: resumo de todos os agentes que a pessoa vê. */
export function AssistantSummary({ items }: { items: AssistantAdminItem[] }) {
    const summary = useMemo(() => ({
        total: items.length,
        published: items.filter((item) => item.published).length,
        runsToday: items.reduce((sum, item) => sum + (item.stats?.runs_today ?? 0), 0),
        changed: items.filter((item) => item.draft_changed).length,
        unpublished: items.filter((item) => !item.published).length,
        canAct: items.filter((item) => item.can_act).length,
        withoutDevice: items.filter((item) => item.live_without_ai_devices).length,
    }), [items]);

    return (
        <AgentMetrics
            label="Resumo de todos os agentes"
            metrics={[
                {
                    label: "Agentes",
                    icon: <Bot size={15} aria-hidden="true" />,
                    value: summary.total,
                    hint: `${plural(summary.published, "publicado", "publicados")}`,
                },
                {
                    label: "Execuções hoje",
                    icon: <Activity size={15} aria-hidden="true" />,
                    value: summary.runsToday,
                    hint: "Desde 0h, no horário do Lion",
                },
                {
                    label: "Rascunhos com mudanças",
                    icon: <FilePen size={15} aria-hidden="true" />,
                    value: summary.changed,
                    hint: `${plural(summary.unpublished, "agente não publicado", "agentes não publicados")}`,
                },
                {
                    label: "Podem agir",
                    icon: <Zap size={15} aria-hidden="true" />,
                    value: summary.canAct,
                    hint: summary.withoutDevice
                        ? `${plural(summary.withoutDevice, "publicado sem máquina de IA", "publicados sem máquina de IA")}`
                        : "Pedem aprovação antes de agir",
                },
            ]}
        />
    );
}

export interface AssistantCatalogProps {
    items: AssistantAdminItem[];
    loading: boolean;
    folders: FolderItem[];
    providerNames: Map<number, string>;
    sourceNames: Map<number, string>;
    roleNames: Map<number, string>;
    aiDeviceNames: Map<string, string>;
    inFolder: boolean;
    canManage: boolean;
    optionsReady: boolean;
    busyId: number | null;
    favoriteBusyId: number | null;
    onEdit: (item: AssistantAdminItem) => void;
    onTest: (item: AssistantAdminItem) => void;
    onReleases: (item: AssistantAdminItem) => void;
    onDuplicate: (item: AssistantAdminItem) => void;
    onFavorite: (item: AssistantAdminItem) => void;
    onPublish: (item: AssistantAdminItem) => void;
    onUnpublish: (item: AssistantAdminItem) => void;
    onCancelPublication: (item: AssistantAdminItem) => void;
    onDevices: (item: AssistantAdminItem) => void;
    onRemove: (item: AssistantAdminItem) => void;
}

export default function AssistantCatalog({
    items,
    loading,
    folders,
    providerNames,
    sourceNames,
    roleNames,
    aiDeviceNames,
    inFolder,
    canManage,
    optionsReady,
    busyId,
    favoriteBusyId,
    onEdit,
    onTest,
    onReleases,
    onDuplicate,
    onFavorite,
    onPublish,
    onUnpublish,
    onCancelPublication,
    onDevices,
    onRemove,
}: AssistantCatalogProps) {
    const filtersId = useId();
    const [query, setQuery] = useState("");
    const [tab, setTab] = useState<TabId>("all");
    const [answer, setAnswer] = useState<AnswerFilter>("all");
    const [onlyChanged, setOnlyChanged] = useState(false);
    const [sort, setSort] = useState<SortKey>("name");
    const [view, setView] = useState<AgentViewMode>("grid");
    const [filtersOpen, setFiltersOpen] = useState(false);

    const extraFilters = (answer !== "all" ? 1 : 0) + (onlyChanged ? 1 : 0);
    const filtersActive = Boolean(query.trim()) || tab !== "all" || extraFilters > 0;

    const counts = useMemo(() => ({
        all: items.length,
        published: items.filter((item) => item.published).length,
        drafts: items.filter((item) => !item.published).length,
        favorites: items.filter((item) => item.is_favorite).length,
    }), [items]);

    const visible = useMemo(() => {
        const needle = normalize(query.trim());
        const filtered = items.filter((item) => {
            if (needle && !normalize(`${item.name} ${item.description ?? ""}`).includes(needle)) return false;
            if (tab === "published" && !item.published) return false;
            if (tab === "drafts" && item.published) return false;
            if (tab === "favorites" && !item.is_favorite) return false;
            if (answer === "lion" && item.mode === "responder") return false;
            if (answer === "responder" && item.mode !== "responder") return false;
            if (onlyChanged && !item.draft_changed) return false;
            return true;
        });
        const byName = (a: AssistantAdminItem, b: AssistantAdminItem) => a.name.localeCompare(b.name, "pt-BR");
        return [...filtered].sort((a, b) => {
            if (sort === "updated") return (b.updated_at ?? "").localeCompare(a.updated_at ?? "") || byName(a, b);
            if (sort === "runs_today") return (b.stats?.runs_today ?? 0) - (a.stats?.runs_today ?? 0) || byName(a, b);
            return byName(a, b);
        });
    }, [items, query, tab, answer, onlyChanged, sort]);

    const clearFilters = () => {
        setQuery("");
        setTab("all");
        setAnswer("all");
        setOnlyChanged(false);
    };

    const menuItems = (item: AssistantAdminItem): AgentMenuItem[] => {
        const entries: AgentMenuItem[] = [];
        if (item.can_edit) {
            entries.push({ label: "Versões", icon: <History size={15} aria-hidden="true" />, onSelect: () => onReleases(item) });
            if (item.published || item.pending_version) {
                entries.push({ label: "Máquinas", icon: <Server size={15} aria-hidden="true" />, onSelect: () => onDevices(item) });
            }
        }
        entries.push({ label: "Duplicar", icon: <Copy size={15} aria-hidden="true" />, onSelect: () => onDuplicate(item) });
        if (canManage) {
            if ((item.published || item.pending_version) && item.draft_changed) {
                entries.push({
                    label: `Publicar v${item.next_version} do rascunho`,
                    icon: <Send size={15} aria-hidden="true" />,
                    onSelect: () => onPublish(item),
                });
            }
            if (item.pending_version) {
                entries.push({
                    label: `Cancelar publicação da v${item.pending_version}`,
                    icon: <Undo2 size={15} aria-hidden="true" />,
                    onSelect: () => onCancelPublication(item),
                });
            }
            if (item.published) {
                entries.push({ label: "Retirar publicação", icon: <Undo2 size={15} aria-hidden="true" />, onSelect: () => onUnpublish(item) });
            } else if (!item.pending_version) {
                entries.push({ label: `Publicar v${item.next_version}`, icon: <Send size={15} aria-hidden="true" />, onSelect: () => onPublish(item) });
            }
            entries.push({ label: "Excluir", icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => onRemove(item) });
        }
        return entries;
    };

    const statusOf = (item: AssistantAdminItem): AgentBadge => (item.published
        ? { label: `Publicado${item.published_version ? ` · v${item.published_version}` : ""}`, tone: "success" }
        : { label: "Rascunho", tone: "neutral" });

    const flagsOf = (item: AssistantAdminItem): AgentBadge[] => {
        const flags: AgentBadge[] = [];
        if (item.pending_version) flags.push({ label: `Preparando v${item.pending_version}`, tone: "warning" });
        if ((item.published || item.pending_version) && item.draft_changed) flags.push({ label: "Rascunho com mudanças", tone: "warning" });
        if (item.live_without_ai_devices) flags.push({ label: "Publicado sem máquina de IA", tone: "danger" });
        if (item.can_act) flags.push({ label: "Pode agir", tone: "warning" });
        return flags;
    };

    const answerOf = (item: AssistantAdminItem): string => {
        if (item.mode === "responder") return `A própria fonte responde (${SOURCE_MODE_LABELS.responder})`;
        const provider = item.provider_id ? providerNames.get(item.provider_id) ?? `Provedor #${item.provider_id}` : "Sem provedor";
        return item.model ? `${provider} · ${item.model}` : provider;
    };

    return (
        <div className="assistant-catalog">
            <AgentCatalogBar<TabId>
                tabsLabel="Filtrar por situação"
                tabs={[
                    { id: "all", label: "Todos", count: counts.all },
                    { id: "published", label: "Publicados", count: counts.published },
                    { id: "drafts", label: "Rascunhos", count: counts.drafts },
                    { id: "favorites", label: "Favoritos", count: counts.favorites, icon: <Star size={14} aria-hidden="true" /> },
                ]}
                activeTab={tab}
                onTabChange={setTab}
                searchLabel="Buscar agente"
                searchPlaceholder="Pesquisar agentes..."
                query={query}
                onQueryChange={setQuery}
                filtersActive={extraFilters}
                filtersOpen={filtersOpen}
                filtersPanelId={filtersId}
                onToggleFilters={() => setFiltersOpen((value) => !value)}
                view={view}
                onViewChange={setView}
            />

            {filtersOpen && (
                <div className="agent-filters" id={filtersId} role="group" aria-label="Mais filtros">
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor={`${filtersId}-answer`}>Quem responde</label>
                        <PremiumSelect
                            id={`${filtersId}-answer`}
                            aria-label="Quem responde"
                            value={answer}
                            onChange={(event) => setAnswer(event.target.value as AnswerFilter)}
                        >
                            <option value="all">Todos</option>
                            <option value="lion">A IA do Lion</option>
                            <option value="responder">A própria fonte</option>
                        </PremiumSelect>
                    </div>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor={`${filtersId}-sort`}>Ordenar por</label>
                        <PremiumSelect
                            id={`${filtersId}-sort`}
                            aria-label="Ordenar por"
                            value={sort}
                            onChange={(event) => setSort(event.target.value as SortKey)}
                        >
                            <option value="name">Nome</option>
                            <option value="updated">Atualizado recentemente</option>
                            <option value="runs_today">Execuções hoje</option>
                        </PremiumSelect>
                    </div>
                    <Switch
                        label="Só com mudanças no rascunho"
                        checked={onlyChanged}
                        onChange={(event) => setOnlyChanged(event.target.checked)}
                    />
                </div>
            )}

            <p className="assistant-catalog__count" role="status" aria-live="polite">
                {visible.length === items.length
                    ? plural(items.length, "agente", "agentes")
                    : `${visible.length} de ${plural(items.length, "agente", "agentes")}`}
            </p>

            {!loading && visible.length === 0 ? (
                filtersActive ? (
                    <EmptyState
                        compact
                        icon={<Bot size={20} strokeWidth={1.8} />}
                        title="Nenhum agente com esses filtros"
                        description="Mude a busca, a aba ou os filtros para ver mais agentes."
                        action={<Button variant="secondary" size="sm" onClick={clearFilters}>Limpar filtros</Button>}
                    />
                ) : (
                    <EmptyState
                        compact
                        icon={<Bot size={20} strokeWidth={1.8} />}
                        title={inFolder ? "Nenhum agente nesta pasta" : "Nenhum agente"}
                        description={inFolder
                            ? "Crie um agente aqui ou mova um agente para esta pasta pelo botão Editar."
                            : "Crie o primeiro agente com Novo agente."}
                    />
                )
            ) : (
                <ul className={`agent-grid agent-grid--${view}`} aria-busy={loading} aria-label="Agentes">
                    {visible.map((item) => {
                        const busy = busyId === item.id;
                        return (
                            <AgentCard
                                key={item.id}
                                className="assistant-card"
                                busy={busy}
                                icon={<AgentIcon name={item.icon} size={20} />}
                                title={item.name}
                                description={item.description}
                                status={statusOf(item)}
                                flags={flagsOf(item)}
                                menu={<AgentActionMenu label={`Mais ações de ${item.name}`} items={menuItems(item)} disabled={busy} />}
                                details={(
                                    <>
                                        <span className="agent-entity__model"><Sparkles size={14} aria-hidden="true" /><span>{answerOf(item)}</span></span>
                                        <span className="agent-entity__chips">
                                            <AgentChip icon={<Database size={13} aria-hidden="true" />} title={item.source_ids.map((id) => sourceNames.get(id) ?? `Fonte #${id}`).join(", ") || undefined}>
                                                {plural(item.source_ids.length, "fonte", "fontes")}
                                            </AgentChip>
                                            {(item.knowledge_base_ids ?? []).length > 0 && (
                                                <AgentChip icon={<Library size={13} aria-hidden="true" />}>
                                                    {plural((item.knowledge_base_ids ?? []).length, "base", "bases")}
                                                </AgentChip>
                                            )}
                                            {(item.mcp_servers ?? []).length > 0 && (
                                                <AgentChip icon={<Zap size={13} aria-hidden="true" />}>
                                                    {plural((item.mcp_servers ?? []).length, "servidor MCP", "servidores MCP")}
                                                </AgentChip>
                                            )}
                                            {item.output_format === "json" && (
                                                <AgentChip icon={<Braces size={13} aria-hidden="true" />}>Saída em JSON</AgentChip>
                                            )}
                                            <AgentChip icon={<Server size={13} aria-hidden="true" />} title={item.ai_device_ids.map((id) => aiDeviceNames.get(id) ?? id).join(", ") || undefined}>
                                                {item.ai_device_ids.length ? plural(item.ai_device_ids.length, "máquina", "máquinas") : "Sem máquina de IA"}
                                            </AgentChip>
                                        </span>
                                    </>
                                )}
                                extra={view === "list" ? (
                                    <dl className="agent-entity__facts">
                                        <div><dt>Execuções hoje</dt><dd>{item.stats?.runs_today ?? 0}</dd></div>
                                        <div><dt>Sucesso (7 dias)</dt><dd>{formatRate(item.stats?.success_rate ?? null)}</dd></div>
                                        <div><dt>Tempo médio (7 dias)</dt><dd>{formatDuration(item.stats?.avg_duration_ms ?? null)}</dd></div>
                                        <div><dt><Folder size={13} aria-hidden="true" />Pasta</dt><dd>{formatFolderPath(folderPath(folders, item.folder_id))}</dd></div>
                                        <div><dt><UserRound size={13} aria-hidden="true" />Responsável</dt><dd>{item.owner_name ?? "Sem responsável"}</dd></div>
                                        <div>
                                            <dt><ShieldCheck size={13} aria-hidden="true" />Perfis</dt>
                                            <dd>{item.role_ids.length ? item.role_ids.map((id) => roleNames.get(id) ?? `Perfil #${id}`).join(", ") : "Nenhum perfil"}</dd>
                                        </div>
                                        <div><dt>Atualizado</dt><dd>{formatAssistantDate(item.updated_at)}</dd></div>
                                    </dl>
                                ) : null}
                                primary={item.can_edit ? (
                                    <Button variant="secondary" size="sm" className="agent-entity__start" disabled={busy} onClick={() => onTest(item)}>
                                        <FlaskConical size={15} aria-hidden="true" />Testar rascunho
                                    </Button>
                                ) : null}
                                actions={(
                                    <>
                                        {item.can_edit && (
                                            <IconButton
                                                size="sm"
                                                label={`Editar ${item.name}`}
                                                tooltip="Editar"
                                                icon={<Pencil size={15} aria-hidden="true" />}
                                                disabled={!optionsReady || busy}
                                                onClick={() => onEdit(item)}
                                            />
                                        )}
                                        <IconButton
                                            size="sm"
                                            label={item.is_favorite ? `Tirar ${item.name} dos favoritos` : `Marcar ${item.name} como favorito`}
                                            tooltip={item.is_favorite ? "Tirar dos favoritos" : "Marcar como favorito"}
                                            icon={<Star size={15} aria-hidden="true" className={item.is_favorite ? "assistant-card__star--on" : undefined} />}
                                            aria-pressed={item.is_favorite}
                                            busy={favoriteBusyId === item.id}
                                            onClick={() => onFavorite(item)}
                                        />
                                    </>
                                )}
                            />
                        );
                    })}
                </ul>
            )}
        </div>
    );
}
