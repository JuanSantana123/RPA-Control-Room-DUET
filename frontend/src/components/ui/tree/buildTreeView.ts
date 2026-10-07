import type { TreeItem, TreeItemId, TreeView, TreeViewNode } from "./types";

const collator = new Intl.Collator("pt-BR", { numeric: true, sensitivity: "base" });

function normalize(value: string): string {
    return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR").trim();
}

/** Constrói uma visão ordenada, pesquisável e tolerante a dados hierárquicos inválidos. */
export function buildTreeView<Id extends TreeItemId, T extends TreeItem<Id>>(
    items: readonly T[],
    query: string,
    expandedIds: ReadonlySet<Id>,
    selectedId: Id | null,
): TreeView<T> {
    const byId = new Map<Id, T>();
    for (const item of items) byId.set(item.id, item);

    const children = new Map<Id | null, T[]>();
    for (const item of items) {
        const parentId = item.parentId !== null && byId.has(item.parentId) ? item.parentId : null;
        const siblings = children.get(parentId) ?? [];
        siblings.push(item);
        children.set(parentId, siblings);
    }
    for (const siblings of children.values()) siblings.sort((a, b) => collator.compare(a.name, b.name));

    const term = normalize(query);
    const matchedIds = new Set<Id>();
    if (term) for (const item of items) if (normalize(item.name).includes(term)) matchedIds.add(item.id);

    const visibleIds = new Set<Id>();
    const includeAncestors = (id: Id) => {
        const visited = new Set<Id>();
        let current = byId.get(id);
        while (current && !visited.has(current.id)) {
            visited.add(current.id);
            visibleIds.add(current.id);
            current = current.parentId === null ? undefined : byId.get(current.parentId);
        }
    };
    const includeDescendants = (id: Id, visited = new Set<Id>()) => {
        if (visited.has(id)) return;
        visited.add(id);
        visibleIds.add(id);
        for (const child of children.get(id) ?? []) includeDescendants(child.id, visited);
    };
    if (term) {
        for (const id of matchedIds) {
            includeAncestors(id);
            includeDescendants(id);
        }
    } else {
        for (const item of items) visibleIds.add(item.id);
    }

    const visibleNodes: TreeViewNode<T>[] = [];
    const globalVisited = new Set<Id>();
    const visit = (item: T, level: number, ancestors: ReadonlySet<Id>): TreeViewNode<T> | null => {
        if (!visibleIds.has(item.id) || ancestors.has(item.id)) return null;
        globalVisited.add(item.id);
        const nextAncestors = new Set(ancestors).add(item.id);
        const childNodes = (children.get(item.id) ?? [])
            .map((child) => visit(child, level + 1, nextAncestors))
            .filter((node): node is TreeViewNode<T> => node !== null);
        const node: TreeViewNode<T> = {
            item,
            level,
            selected: item.id === selectedId,
            expanded: Boolean(term) || expandedIds.has(item.id),
            matched: matchedIds.has(item.id),
            children: childNodes,
        };
        visibleNodes.push(node);
        return node;
    };
    const roots = (children.get(null) ?? [])
        .map((item) => visit(item, 1, new Set()))
        .filter((node): node is TreeViewNode<T> => node !== null);
    for (const item of items) {
        if (!globalVisited.has(item.id) && visibleIds.has(item.id)) {
            const node = visit(item, 1, new Set());
            if (node) roots.push(node);
        }
    }
    return { roots, visibleNodes, visibleIds, matchedIds };
}

export function moveTreeFocus(current: HTMLElement, direction: "previous" | "next"): void {
    const tree = current.closest<HTMLElement>("[role='tree']");
    if (!tree) return;
    const items = [...tree.querySelectorAll<HTMLElement>("[data-tree-select='true']")]
        .filter((item) => item.offsetParent !== null && !item.hasAttribute("disabled"));
    const index = items.indexOf(current);
    const target = direction === "next" ? items[index + 1] : items[index - 1];
    target?.focus();
}
