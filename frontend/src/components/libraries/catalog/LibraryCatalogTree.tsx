/**
 * ÁRVORE VISUAL DO CATÁLOGO DE BIBLIOTECAS
 * ==========================================
 *
 * Responsável somente pela renderização recursiva da árvore:
 *
 * - pastas;
 * - libraries;
 * - expansão/recolhimento;
 * - menus contextuais;
 * - callbacks de ações.
 *
 * IMPORTANTE
 * ----------
 * Este componente NÃO realiza chamadas HTTP e NÃO mantém regra
 * de negócio. Todas as ações são devolvidas ao componente pai.
 */

import {
    ChevronDown,
    ChevronRight,
    FileCode2,
    Folder,
    FolderPlus,
    MoreVertical,
    Move,
    Pencil,
    Plus,
    RotateCcw,
    Trash2,
} from "lucide-react";

import type {
    LibraryCatalogItem,
    LibraryFolderTreeNode,
    LibraryTreeNode,
} from "../types/libraries";
import { moveTreeFocus } from "../../ui/tree/buildTreeView";
import { t } from "../../../i18n/index.ts";


interface LibraryCatalogTreeProps {
    canCreate: boolean;

    canEdit: boolean;

    canDelete: boolean;

    nodes: LibraryTreeNode[];

    searchValue: string;

    expandedFolders: Set<number>;

    selectedFolderId: number | null;

    selectedLibraryId: number | null;

    openFolderMenu: number | null;

    openLibraryMenu: number | null;

    onToggleFolder: (
        folderId: number
    ) => void;

    onSelectFolder: (
        folder: LibraryFolderTreeNode
    ) => void;

    onSelectLibrary: (
        library: LibraryCatalogItem
    ) => void | Promise<void>;

    onOpenFolderMenu: (
        folderId: number | null
    ) => void;

    onOpenLibraryMenu: (
        libraryId: number | null
    ) => void;

    onCreateFolder: (
        parentId: number | null
    ) => void;

    onCreateLibrary: (
        folderId: number | null
    ) => void;

    onRenameFolder: (
        folder: LibraryFolderTreeNode
    ) => void;

    onMoveFolder: (
        folder: LibraryFolderTreeNode
    ) => void;

    onEditLibrary: (
        library: LibraryCatalogItem
    ) => void;

    onMoveLibrary: (
        library: LibraryCatalogItem
    ) => void;

    onDeleteFolder: (
        folder: LibraryFolderTreeNode
    ) => void;

    onDeactivateLibrary: (
        library: LibraryCatalogItem
    ) => void;

    onReactivateLibrary: (
        library: LibraryCatalogItem
    ) => void | Promise<void>;
}


function LibraryCatalogTree({
    canCreate,
    canEdit,
    canDelete,
    nodes,
    searchValue,
    expandedFolders,
    selectedFolderId,
    selectedLibraryId,
    openFolderMenu,
    openLibraryMenu,
    onToggleFolder,
    onSelectFolder,
    onSelectLibrary,
    onOpenFolderMenu,
    onOpenLibraryMenu,
    onCreateFolder,
    onCreateLibrary,
    onRenameFolder,
    onMoveFolder,
    onEditLibrary,
    onMoveLibrary,
    onDeleteFolder,
    onDeactivateLibrary,
    onReactivateLibrary,
}: LibraryCatalogTreeProps) {

    const renderNode = (
        node: LibraryTreeNode,
        level: number = 0
    ): React.ReactNode => {
        // ----------------------------------------------------
        // LIBRARY
        // ----------------------------------------------------

        if (node.type === "library") {
            const selected =
                selectedLibraryId === node.id;

            return (
                <div
                    key={`library-${node.id}`}
                    className="library-catalog-node"
                    role="treeitem"
                    aria-level={level + 1}
                    aria-selected={selected}
                >
                    <div
                        className={`library-catalog-row library-catalog-library-row ${
                            selected
                                ? "library-catalog-row-selected"
                                : ""
                        }`}
                        style={{
                            paddingLeft: `${12 + level * 22}px`,
                        }}
                    >
                        <button
                            type="button"
                            className="library-catalog-main-button"
                            data-tree-select="true"
                            aria-label={t("{name}, biblioteca", { name: node.name })}
                            aria-pressed={selected}
                            onClick={(event) => {
                                event.stopPropagation();
                                void onSelectLibrary(node);
                            }}
                            onKeyDown={(event) => {
                                if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                                    event.preventDefault();
                                    moveTreeFocus(event.currentTarget, event.key === "ArrowDown" ? "next" : "previous");
                                }
                            }}
                        >
                            <span className="library-catalog-spacer" aria-hidden="true" />
                            <FileCode2
                                className="library-catalog-library-icon"
                                size={16}
                                strokeWidth={1.8}
                            />

                            <span className="library-catalog-text">
                                <strong className="library-catalog-name">
                                    {node.name}
                                </strong>

                                <small className="library-catalog-import">
                                    {node.import_name}
                                </small>
                            </span>
                        </button>

                        <div className="library-catalog-actions">
                            <button
                                type="button"
                                className="library-catalog-menu-button"
                                aria-label={t("Ações de {name}", { name: node.name })}
                                title={t("Ações da biblioteca")}
                                onClick={(event) => {
                                    event.stopPropagation();
                                    onOpenFolderMenu(null);
                                    onOpenLibraryMenu(
                                        openLibraryMenu === node.id
                                            ? null
                                            : node.id
                                    );
                                }}
                            >
                                <MoreVertical
                                    size={16}
                                    strokeWidth={1.8}
                                />
                            </button>

                            {openLibraryMenu === node.id && (
                                <div
                                    className="library-catalog-context-menu"
                                    role="menu"
                                    onClick={(event) =>
                                        event.stopPropagation()
                                    }
                                >
                                    <button
                                        type="button"
                                        role="menuitem"
                                        onClick={() => {
                                            onOpenLibraryMenu(null);

                                            void onSelectLibrary(
                                                node
                                            );
                                        }}
                                    >
                                        <FileCode2 size={15} />
                                        <span>
                                            {t("Ver detalhes")}
                                        </span>
                                    </button>

                                    {node.is_active && (canEdit || canDelete) ? (
                                        <>
                                            {canEdit && <button
                                                type="button"
                                                role="menuitem"
                                                onClick={() => {
                                                    onOpenLibraryMenu(
                                                        null
                                                    );

                                                    onEditLibrary(
                                                        node
                                                    );
                                                }}
                                            >
                                                <Pencil size={15} />
                                                <span>
                                                    {t("Editar metadados")}
                                                </span>
                                            </button>}

                                            {canEdit && <button
                                                type="button"
                                                role="menuitem"
                                                onClick={() => {
                                                    onOpenLibraryMenu(
                                                        null
                                                    );

                                                    onMoveLibrary(
                                                        node
                                                    );
                                                }}
                                            >
                                                <Move size={15} />
                                                <span>
                                                    {t("Mover para pasta")}
                                                </span>
                                            </button>}

                                            {canDelete && <button
                                                type="button"
                                                role="menuitem"
                                                className="library-context-danger"
                                                onClick={() => {
                                                    onOpenLibraryMenu(
                                                        null
                                                    );

                                                    onDeactivateLibrary(
                                                        node
                                                    );
                                                }}
                                            >
                                                <Trash2 size={15} />
                                                <span>
                                                    {t("Desativar")}
                                                </span>
                                            </button>}
                                        </>
                                    ) : !node.is_active && canEdit ? (
                                        <button
                                            type="button"
                                            role="menuitem"
                                            onClick={() => {
                                                onOpenLibraryMenu(
                                                    null
                                                );

                                                void onReactivateLibrary(
                                                    node
                                                );
                                            }}
                                        >
                                            <RotateCcw size={15} />
                                            <span>
                                                {t("Reativar")}
                                            </span>
                                        </button>
                                    ) : null}
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            );
        }


        // ----------------------------------------------------
        // PASTA
        // ----------------------------------------------------

        const hasChildren =
            node.children.length > 0;

        const forceExpanded =
            Boolean(searchValue.trim());

        const expanded =
            forceExpanded ||
            expandedFolders.has(node.id);

        const selected =
            selectedFolderId === node.id;

        return (
            <div
                key={`folder-${node.id}`}
                className="library-catalog-node"
                role="treeitem"
                aria-level={level + 1}
                aria-selected={selected}
                aria-expanded={hasChildren ? expanded : undefined}
            >
                <div
                    className={`library-catalog-row ${
                        selected
                            ? "library-catalog-row-selected"
                            : ""
                    }`}
                    style={{
                        paddingLeft: `${12 + level * 22}px`,
                    }}
                >
                    {hasChildren ? (
                        <button
                            type="button"
                            className="library-catalog-expand"
                            onClick={(event) => {
                                event.stopPropagation();
                                onToggleFolder(node.id);
                            }}
                            aria-label={
                                expanded
                                    ? t("Recolher {name}", { name: node.name })
                                    : t("Expandir {name}", { name: node.name })
                            }
                        >
                            {expanded ? (
                                <ChevronDown size={15} />
                            ) : (
                                <ChevronRight size={15} />
                            )}
                        </button>
                    ) : null}

                    <button
                        type="button"
                        className="library-catalog-main-button"
                        data-tree-select="true"
                        aria-label={t("{name}, pasta", { name: node.name })}
                        aria-pressed={selected}
                        onClick={(event) => {
                            event.stopPropagation();
                            onSelectFolder(node);
                        }}
                        onKeyDown={(event) => {
                            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                                event.preventDefault();
                                moveTreeFocus(event.currentTarget, event.key === "ArrowDown" ? "next" : "previous");
                            } else if (event.key === "ArrowRight" && hasChildren && !expanded) {
                                event.preventDefault();
                                onToggleFolder(node.id);
                            } else if (event.key === "ArrowLeft" && hasChildren && expanded) {
                                event.preventDefault();
                                onToggleFolder(node.id);
                            }
                        }}
                    >
                        {!hasChildren && (
                            <span className="library-catalog-spacer" aria-hidden="true" />
                        )}
                        <Folder
                            className="library-catalog-folder-icon"
                            size={16}
                            strokeWidth={1.8}
                        />

                        <span className="library-catalog-text">
                            <strong className="library-catalog-name">
                                {node.name}
                            </strong>

                            <small className="library-catalog-child-count">
                                {node.children.length === 1 ? t("{n} item", { n: node.children.length }) : t("{n} itens", { n: node.children.length })}
                            </small>
                        </span>
                    </button>

                    {(canCreate || canEdit || canDelete) && <div className="library-catalog-actions">
                        <button
                            type="button"
                            className="library-catalog-menu-button"
                            aria-label={t("Ações da pasta {name}", { name: node.name })}
                            title={t("Ações da pasta")}
                            onClick={(event) => {
                                event.stopPropagation();
                                onOpenLibraryMenu(null);
                                onOpenFolderMenu(
                                    openFolderMenu === node.id
                                        ? null
                                        : node.id
                                );
                            }}
                        >
                            <MoreVertical
                                size={16}
                                strokeWidth={1.8}
                            />
                        </button>

                        {openFolderMenu === node.id && (
                            <div
                                className="library-catalog-context-menu"
                                role="menu"
                                onClick={(event) =>
                                    event.stopPropagation()
                                }
                            >
                                {canCreate && <button
                                    type="button"
                                    role="menuitem"
                                    onClick={() =>
                                        onCreateFolder(node.id)
                                    }
                                >
                                    <FolderPlus size={15} />
                                    <span>{t("Criar subpasta")}</span>
                                </button>}

                                {canCreate && <button
                                    type="button"
                                    role="menuitem"
                                    onClick={() =>
                                        onCreateLibrary(node.id)
                                    }
                                >
                                    <Plus size={15} />
                                    <span>{t("Nova biblioteca aqui")}</span>
                                </button>}

                                {canEdit && <button
                                    type="button"
                                    role="menuitem"
                                    onClick={() =>
                                        onRenameFolder(node)
                                    }
                                >
                                    <Pencil size={15} />
                                    <span>{t("Renomear")}</span>
                                </button>}

                                {canEdit && <button
                                    type="button"
                                    role="menuitem"
                                    onClick={() =>
                                        onMoveFolder(node)
                                    }
                                >
                                    <Move size={15} />
                                    <span>{t("Mover pasta")}</span>
                                </button>}

                                {canDelete && <button
                                    type="button"
                                    role="menuitem"
                                    className="library-context-danger"
                                    onClick={() =>
                                        onDeleteFolder(node)
                                    }
                                >
                                    <Trash2 size={15} />
                                    <span>{t("Excluir pasta")}</span>
                                </button>}
                            </div>
                        )}
                    </div>}
                </div>

                {expanded && hasChildren && (
                    <div className="library-catalog-children" role="group">
                        {node.children.map((child) =>
                            renderNode(
                                child,
                                level + 1
                            )
                        )}
                    </div>
                )}
            </div>
        );
    };


    return (
        <>
            {nodes.map((node) =>
                renderNode(node)
            )}
        </>
    );
}


export default LibraryCatalogTree;
