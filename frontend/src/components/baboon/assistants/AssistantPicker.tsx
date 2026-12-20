// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ESCOLHA DO ASSISTENTE (CONVERSAR)
// ============================================================
//
// Lista sempre visível dos assistentes liberados para a pessoa:
//
// - pastas dentro de pastas, montadas a partir de folder_path (a
//   conversa só recebe os nomes das pastas, nunca os ids);
// - em cada nível, pastas primeiro e depois assistentes, em ordem
//   alfabética;
// - a pasta do assistente escolhido começa aberta; recolher a pasta
//   não perde a escolha (o caminho aparece no painel ao lado);
// - a busca acha assistentes e pastas pelo nome e mostra as pastas
//   acima deles como contexto;
// - "Recentes" guarda só ids de assistentes neste navegador
//   (estado de interface, sem conteúdo de conversa).
// ============================================================

import { ChevronDown, ChevronRight, Folder, FolderOpen } from "lucide-react";
import { useMemo, useState, type KeyboardEvent, type ReactNode } from "react";

import type { AssistantPublicItem } from "../../../types/baboonAssistants";
import SearchField from "../../ui/SearchField";
import { buildTreeView, moveTreeFocus } from "../../ui/tree/buildTreeView";
import type { TreeItem, TreeViewNode } from "../../ui/tree/types";
import { AgentIcon } from "./agentIcons";
import { formatFolderPath } from "./assistantFolders";
import { t } from "../../../i18n/index.ts";

interface PickerItem extends TreeItem<string> {
    assistant: AssistantPublicItem | null;
}

const folderKey = (path: readonly string[]) => `f:${path.join("\u0000")}`;
const assistantKey = (id: number) => `a:${id}`;

function buildItems(assistants: readonly AssistantPublicItem[]): PickerItem[] {
    const folders = new Map<string, PickerItem>();
    const items: PickerItem[] = [];
    for (const assistant of assistants) {
        let parentId: string | null = null;
        assistant.folder_path.forEach((name, index) => {
            const id = folderKey(assistant.folder_path.slice(0, index + 1));
            const existing = folders.get(id);
            if (existing) {
                existing.count = (existing.count ?? 0) + 1;
            } else {
                folders.set(id, { id, parentId, name, count: 1, assistant: null });
            }
            parentId = id;
        });
        items.push({ id: assistantKey(assistant.id), parentId, name: assistant.name, assistant });
    }
    return [...folders.values(), ...items];
}

function ancestorFolders(assistant: AssistantPublicItem | null): string[] {
    if (!assistant) return [];
    return assistant.folder_path.map((_, index) => folderKey(assistant.folder_path.slice(0, index + 1)));
}

function onTreeKeyDown(event: KeyboardEvent<HTMLButtonElement>, toggle?: { open: boolean; run: () => void }) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        moveTreeFocus(event.currentTarget, event.key === "ArrowDown" ? "next" : "previous");
    } else if (toggle && ((event.key === "ArrowRight" && !toggle.open) || (event.key === "ArrowLeft" && toggle.open))) {
        event.preventDefault();
        toggle.run();
    }
}

interface AssistantPickerProps {
    assistants: readonly AssistantPublicItem[];
    selectedId: number | null;
    recentIds: readonly number[];
    disabled?: boolean;
    onSelect: (id: number) => void;
}

export default function AssistantPicker({ assistants, selectedId, recentIds, disabled = false, onSelect }: AssistantPickerProps) {
    const [query, setQuery] = useState("");
    const selected = assistants.find((item) => item.id === selectedId) ?? null;
    const [expanded, setExpanded] = useState<Set<string>>(() => new Set(ancestorFolders(selected)));
    const items = useMemo(() => buildItems(assistants), [assistants]);
    const view = useMemo(
        () => buildTreeView(items, query, expanded, selectedId === null ? null : assistantKey(selectedId)),
        [items, query, expanded, selectedId],
    );
    const searching = Boolean(query.trim());
    const recents = recentIds
        .map((id) => assistants.find((item) => item.id === id))
        .filter((item): item is AssistantPublicItem => Boolean(item));

    const toggle = (id: string) => {
        setExpanded((current) => {
            const next = new Set(current);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
        });
    };

    const choose = (assistant: AssistantPublicItem) => {
        // Abre o caminho do assistente escolhido (útil ao vir de Recentes).
        setExpanded((current) => new Set([...current, ...ancestorFolders(assistant)]));
        onSelect(assistant.id);
    };

    const assistantButton = (assistant: AssistantPublicItem, detail: string) => (
        <button
            type="button"
            className="assistant-picker__assistant"
            data-tree-select="true"
            aria-current={assistant.id === selectedId ? "true" : undefined}
            disabled={disabled}
            onClick={() => choose(assistant)}
            onKeyDown={(event) => onTreeKeyDown(event)}
        >
            <span className="assistant-picker__avatar" aria-hidden="true"><AgentIcon name={assistant.icon} size={16} /></span>
            <span className="assistant-picker__text">
                <strong>{assistant.name}</strong>
                {detail && <small>{detail}</small>}
            </span>
        </button>
    );

    const renderNode = (node: TreeViewNode<PickerItem>): ReactNode => {
        const { item } = node;
        if (item.assistant) {
            return (
                <li key={item.id} role="treeitem" aria-level={node.level} aria-selected={node.selected} className="assistant-picker__node">
                    {assistantButton(item.assistant, item.assistant.description ?? "")}
                </li>
            );
        }
        const open = node.expanded;
        // Pastas primeiro, depois assistentes; cada grupo já vem em ordem alfabética.
        const children = [...node.children].sort((a, b) => Number(Boolean(a.item.assistant)) - Number(Boolean(b.item.assistant)));
        return (
            <li key={item.id} role="treeitem" aria-level={node.level} aria-expanded={open} aria-selected={false} className="assistant-picker__node">
                <button
                    type="button"
                    className={`assistant-picker__folder${node.matched ? " is-match" : ""}`}
                    data-tree-select="true"
                    disabled={searching}
                    aria-label={open ? t("Recolher pasta {name}, {count} agente(s)", { name: item.name, count: item.count ?? 0 }) : t("Abrir pasta {name}, {count} agente(s)", { name: item.name, count: item.count ?? 0 })}
                    onClick={() => toggle(item.id)}
                    onKeyDown={(event) => onTreeKeyDown(event, { open, run: () => toggle(item.id) })}
                >
                    {open ? <ChevronDown size={15} aria-hidden="true" /> : <ChevronRight size={15} aria-hidden="true" />}
                    {open ? <FolderOpen size={16} aria-hidden="true" /> : <Folder size={16} aria-hidden="true" />}
                    <span className="assistant-picker__folder-name">{item.name}</span>
                    <small className="assistant-picker__count" aria-hidden="true">{item.count}</small>
                </button>
                {open && children.length > 0 && (
                    <ul role="group" className="assistant-picker__group">
                        {children.map(renderNode)}
                    </ul>
                )}
            </li>
        );
    };

    const roots = [...view.roots].sort((a, b) => Number(Boolean(a.item.assistant)) - Number(Boolean(b.item.assistant)));

    return (
        <div className="assistant-picker">
            <SearchField
                id="assistant-picker-search"
                label={t("Buscar agente ou pasta")}
                placeholder={t("Buscar agente ou pasta")}
                value={query}
                onValueChange={setQuery}
                clearLabel={t("Limpar busca de agentes")}
            />
            {!searching && recents.length > 0 && (
                <section className="assistant-picker__section" aria-labelledby="assistant-picker-recent">
                    <h3 className="assistant-picker__label" id="assistant-picker-recent">{t("Recentes")}</h3>
                    <ul className="assistant-picker__group assistant-picker__group--flat">
                        {recents.map((assistant) => (
                            <li key={assistant.id}>{assistantButton(assistant, formatFolderPath(assistant.folder_path))}</li>
                        ))}
                    </ul>
                </section>
            )}
            <section className="assistant-picker__section" aria-labelledby="assistant-picker-all">
                <h3 className="assistant-picker__label" id="assistant-picker-all">
                    {searching ? t("Resultado da busca ({total} agente(s))", { total: [...view.matchedIds].filter((id) => id.startsWith("a:")).length }) : t("Por pasta")}
                </h3>
                {roots.length > 0 ? (
                    <ul className="assistant-picker__tree" role="tree" aria-label={t("Agentes por pasta")}>
                        {roots.map(renderNode)}
                    </ul>
                ) : (
                    <p className="assistant-picker__empty" role="status">{t("Nenhum agente ou pasta com esse nome.")}</p>
                )}
            </section>
        </div>
    );
}
