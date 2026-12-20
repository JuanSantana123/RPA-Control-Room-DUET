// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ÁRVORE DE PASTAS
// ============================================================
//
// Usada na aba Assistentes (pastas reais, com ações) e na
// conversa (pastas montadas a partir de folder_path).
//
// - irmãs em ordem alfabética (buildTreeView);
// - expandir/recolher com setas, Home/End pelo FolderTreeToolbar;
// - recolher uma pasta não perde a seleção: o caminho da pasta
//   selecionada continua visível abaixo da árvore;
// - a busca mostra as pastas encontradas com as pastas acima
//   delas (contexto) e as de dentro.
// ============================================================

import { ChevronDown, ChevronRight, Folder, FolderOpen, Layers } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { FolderTreeToolbar } from "../../ui/FolderTreeToolbar";
import { buildTreeView, moveTreeFocus } from "../../ui/tree/buildTreeView";
import type { TreeItem, TreeViewNode } from "../../ui/tree/types";
import { t } from "../../../i18n/index.ts";

export type AssistantTreeItem = TreeItem<string>;

interface AssistantFolderTreeProps {
    idPrefix: string;
    label: string;
    items: AssistantTreeItem[];
    rootLabel: string;
    rootCount: number;
    selectedId: string | null;
    onSelect: (id: string | null) => void;
    footer?: ReactNode;
}

function ancestorsOf(items: readonly AssistantTreeItem[], id: string | null): string[] {
    const byId = new Map(items.map((item) => [item.id, item]));
    const result: string[] = [];
    const seen = new Set<string>();
    let current = id === null ? undefined : byId.get(id);
    while (current && !seen.has(current.id)) {
        seen.add(current.id);
        result.unshift(current.id);
        current = current.parentId === null ? undefined : byId.get(current.parentId);
    }
    return result;
}

export default function AssistantFolderTree({
    idPrefix,
    label,
    items,
    rootLabel,
    rootCount,
    selectedId,
    onSelect,
    footer,
}: AssistantFolderTreeProps) {
    const [query, setQuery] = useState("");
    // Começa com o caminho da pasta selecionada aberto.
    const [expanded, setExpanded] = useState<Set<string>>(() => new Set(ancestorsOf(items, selectedId).slice(0, -1)));
    const view = useMemo(() => buildTreeView(items, query, expanded, selectedId), [items, query, expanded, selectedId]);
    const selectedPath = useMemo(() => {
        const byId = new Map(items.map((item) => [item.id, item.name]));
        return ancestorsOf(items, selectedId).map((id) => byId.get(id) ?? "");
    }, [items, selectedId]);
    const searching = Boolean(query.trim());

    const toggle = (id: string) => {
        setExpanded((current) => {
            const next = new Set(current);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
        });
    };

    const renderNode = (node: TreeViewNode<AssistantTreeItem>): ReactNode => {
        const { item } = node;
        const hasChildren = node.children.length > 0;
        const open = hasChildren && node.expanded;
        return (
            <li
                key={item.id}
                role="treeitem"
                aria-level={node.level}
                aria-selected={node.selected}
                aria-expanded={hasChildren ? open : undefined}
                className="assistant-tree__node"
            >
                <div
                    className={`assistant-tree__row${node.selected ? " is-selected" : ""}${node.matched ? " is-match" : ""}`}
                    style={{ paddingLeft: `calc(${node.level - 1} * var(--space-4))` }}
                >
                    {hasChildren ? (
                        <button
                            type="button"
                            className="assistant-tree__toggle"
                            aria-label={open ? t("Recolher {name}", { name: item.name }) : t("Expandir {name}", { name: item.name })}
                            disabled={searching}
                            onClick={() => toggle(item.id)}
                        >
                            {open ? <ChevronDown size={15} aria-hidden="true" /> : <ChevronRight size={15} aria-hidden="true" />}
                        </button>
                    ) : (
                        <span className="assistant-tree__spacer" aria-hidden="true" />
                    )}
                    <button
                        type="button"
                        className="assistant-tree__select"
                        data-tree-select="true"
                        aria-current={node.selected ? "true" : undefined}
                        onClick={() => onSelect(item.id)}
                        onKeyDown={(event) => {
                            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                                event.preventDefault();
                                moveTreeFocus(event.currentTarget, event.key === "ArrowDown" ? "next" : "previous");
                            } else if (event.key === "ArrowRight" && hasChildren && !open && !searching) {
                                event.preventDefault();
                                toggle(item.id);
                            } else if (event.key === "ArrowLeft" && hasChildren && open && !searching) {
                                event.preventDefault();
                                toggle(item.id);
                            }
                        }}
                    >
                        {node.selected ? <FolderOpen size={16} aria-hidden="true" /> : <Folder size={16} aria-hidden="true" />}
                        <span className="assistant-tree__name">{item.name}</span>
                        {typeof item.count === "number" && (
                            <small className="assistant-tree__count" aria-label={t("{count} agentes", { count: item.count })}>{item.count}</small>
                        )}
                    </button>
                </div>
                {open && (
                    <ul role="group" className="assistant-tree__group">
                        {node.children.map(renderNode)}
                    </ul>
                )}
            </li>
        );
    };

    return (
        <div className="assistant-tree">
            <FolderTreeToolbar
                searchLabel={t("Buscar em {label}", { label: label.toLocaleLowerCase() })}
                searchPlaceholder={t("Nome da pasta")}
                searchValue={query}
                clearLabel={t("Limpar busca de pastas")}
                summary={searching ? (view.matchedIds.size === 1 ? t("{n} pasta encontrada", { n: view.matchedIds.size }) : t("{n} pastas encontradas", { n: view.matchedIds.size })) : undefined}
                onSearchChange={setQuery}
                onExpandAll={() => setExpanded(new Set(items.map((item) => item.id)))}
                onCollapseAll={() => setExpanded(new Set())}
            />
            <ul className="assistant-tree__list" role="tree" aria-label={label} id={`${idPrefix}-tree`}>
                <li role="treeitem" aria-level={1} aria-selected={selectedId === null} className="assistant-tree__node">
                    <div className={`assistant-tree__row${selectedId === null ? " is-selected" : ""}`}>
                        <button
                            type="button"
                            className="assistant-tree__select"
                            data-tree-select="true"
                            aria-current={selectedId === null ? "true" : undefined}
                            onClick={() => onSelect(null)}
                            onKeyDown={(event) => {
                                if (event.key === "ArrowDown") {
                                    event.preventDefault();
                                    moveTreeFocus(event.currentTarget, "next");
                                }
                            }}
                        >
                            <Layers size={16} aria-hidden="true" />
                            <span className="assistant-tree__name">{rootLabel}</span>
                            <small className="assistant-tree__count" aria-label={t("{rootCount} agentes", { rootCount })}>{rootCount}</small>
                        </button>
                    </div>
                </li>
                {view.roots.map(renderNode)}
            </ul>
            {searching && view.matchedIds.size === 0 && (
                <p className="assistant-tree__hint" role="status">{t("Nenhuma pasta com esse nome.")}</p>
            )}
            {selectedId !== null && (
                <p className="assistant-tree__path" aria-live="polite">
                    <span>{t("Pasta selecionada:")}</span> <strong>{selectedPath.join(" / ")}</strong>
                </p>
            )}
            {footer}
        </div>
    );
}
