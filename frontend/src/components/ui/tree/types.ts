export type TreeItemId = string | number;

export interface TreeItem<Id extends TreeItemId = TreeItemId> {
    id: Id;
    parentId: Id | null;
    name: string;
    count?: number;
    disabled?: boolean;
}

export interface TreeViewNode<T extends TreeItem> {
    item: T;
    level: number;
    selected: boolean;
    expanded: boolean;
    matched: boolean;
    children: TreeViewNode<T>[];
}

export interface TreeView<T extends TreeItem> {
    roots: TreeViewNode<T>[];
    visibleNodes: TreeViewNode<T>[];
    visibleIds: Set<T["id"]>;
    matchedIds: Set<T["id"]>;
}
