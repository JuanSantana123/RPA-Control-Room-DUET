// Coluna da esquerda de Conversas: agente, nova conversa, busca, histórico
// por período e as pastas de agentes (fechadas até a pessoa abrir).

import { ChevronRight, Folder, MessageSquare, PencilLine, Plus, Trash2 } from "lucide-react";
import { useId, useMemo, useState } from "react";

import type { AssistantPublicItem, ConversationSummary } from "../../../types/baboonAssistants";
import { groupConversations } from "../../../utils/conversationGroups";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import SearchField from "../../ui/SearchField";
import { AgentActionMenu } from "./agentUi";
import { AgentIcon } from "./agentIcons";
import { formatAssistantDate } from "./assistantFormat";
import AssistantPicker from "./AssistantPicker";
import { t } from "../../../i18n/index.ts";

interface ListState {
    loading: boolean;
    error: string;
    reload: () => void | Promise<void>;
}

interface AssistantChatSidebarProps {
    agents: AssistantPublicItem[];
    agentsState: ListState;
    selected: AssistantPublicItem | null;
    recentIds: number[];
    conversations: ConversationSummary[];
    conversationsState: ListState;
    activeId: number | null;
    busy: boolean;
    opening: boolean;
    onSelectAgent: (id: number) => void;
    onNew: () => void;
    onOpen: (id: number) => void;
    onRename: (item: ConversationSummary) => void;
    onRemove: (item: ConversationSummary) => void;
}

const plain = (value: string) => value.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase();

export default function AssistantChatSidebar({
    agents,
    agentsState,
    selected,
    recentIds,
    conversations,
    conversationsState,
    activeId,
    busy,
    opening,
    onSelectAgent,
    onNew,
    onOpen,
    onRename,
    onRemove,
}: AssistantChatSidebarProps) {
    const [search, setSearch] = useState("");
    const [foldersOpen, setFoldersOpen] = useState(false);
    const foldersId = useId();
    const term = plain(search.trim());
    const groups = useMemo(
        () => groupConversations(conversations.filter((item) => plain(item.title).includes(term))),
        [conversations, term],
    );

    return (
        <aside className="mcp-panel assistant-chat__sidebar" aria-label={t("Agentes e conversas")}>
            {agentsState.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Agentes desatualizados")}
                    message={agentsState.error}
                    action={{ label: t("Tentar de novo"), onClick: agentsState.reload, busy: agentsState.loading }}
                />
            )}
            <div className="assistant-chat__agent">
                <label className="assistant-chat__label" htmlFor="assistant-chat-agent">{t("Agente")}</label>
                <div className="assistant-chat__agent-row">
                    <AgentIcon name={selected?.icon} size={18} />
                    <PremiumSelect
                        id="assistant-chat-agent"
                        aria-label={t("Agente")}
                        value={selected ? String(selected.id) : ""}
                        disabled={busy || agents.length === 0}
                        onChange={(event) => onSelectAgent(Number(event.target.value))}
                    >
                        {!selected && <option value="">{agentsState.loading ? t("Carregando…") : t("Escolha um agente")}</option>}
                        {agents.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </PremiumSelect>
                </div>
            </div>
            <Button variant="primary" disabled={!selected || busy} onClick={onNew}>
                <Plus size={17} aria-hidden="true" />{t("Nova conversa")}
            </Button>
            <SearchField label={t("Buscar conversas")} placeholder={t("Buscar conversas")} value={search} onValueChange={setSearch} />

            {conversationsState.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Conversas desatualizadas")}
                    message={conversationsState.error}
                    action={{ label: t("Tentar de novo"), onClick: conversationsState.reload, busy: conversationsState.loading }}
                />
            )}
            <div className="assistant-chat__history" aria-busy={conversationsState.loading}>
                {groups.length === 0 && !conversationsState.loading && !conversationsState.error && (
                    <p className="assistant-chat__hint">
                        {conversations.length ? t("Nenhuma conversa com esse nome.") : t("Nenhuma conversa ainda. Faça a primeira pergunta.")}
                    </p>
                )}
                {groups.map((group) => (
                    <section key={group.key} aria-labelledby={`${foldersId}-${group.key}`}>
                        <h3 id={`${foldersId}-${group.key}`} className="assistant-chat__label">{group.label}</h3>
                        <ul className="assistant-conversation-list">
                            {group.items.map((item) => (
                                <li key={item.id} className={`assistant-conversation${activeId === item.id ? " is-active" : ""}`}>
                                    <button
                                        type="button"
                                        className="assistant-conversation__open"
                                        aria-current={activeId === item.id ? "true" : undefined}
                                        title={item.title}
                                        disabled={busy || opening}
                                        onClick={() => onOpen(item.id)}
                                    >
                                        <MessageSquare size={16} aria-hidden="true" />
                                        <span>
                                            <strong>{item.title}</strong>
                                            <small>{formatAssistantDate(item.updated_at)}</small>
                                        </span>
                                    </button>
                                    <AgentActionMenu
                                        label={t("Ações da conversa {title}", { title: item.title })}
                                        disabled={busy}
                                        items={[
                                            { label: t("Renomear"), icon: <PencilLine size={15} aria-hidden="true" />, onSelect: () => onRename(item) },
                                            { label: t("Apagar"), icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => onRemove(item) },
                                        ]}
                                    />
                                </li>
                            ))}
                        </ul>
                    </section>
                ))}
            </div>

            {agents.length > 0 && (
                <div className="assistant-chat__folders">
                    <button
                        type="button"
                        className="assistant-chat__folders-toggle"
                        aria-expanded={foldersOpen}
                        aria-controls={foldersId}
                        onClick={() => setFoldersOpen((value) => !value)}
                    >
                        <Folder size={17} aria-hidden="true" />
                        <span>{t("Pastas de agentes")}</span>
                        <ChevronRight size={16} aria-hidden="true" />
                    </button>
                    <div id={foldersId} hidden={!foldersOpen}>
                        {foldersOpen && (
                            <AssistantPicker
                                assistants={agents}
                                selectedId={selected?.id ?? null}
                                recentIds={recentIds}
                                disabled={busy}
                                onSelect={onSelectAgent}
                            />
                        )}
                    </div>
                </div>
            )}
        </aside>
    );
}
