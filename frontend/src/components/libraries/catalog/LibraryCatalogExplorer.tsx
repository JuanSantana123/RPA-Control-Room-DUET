/**
 * EXPLORADOR DO CATÁLOGO DE BIBLIOTECAS
 * ======================================
 *
 * Responsável por:
 * - busca visual;
 * - totais do catálogo;
 * - estados de loading/vazio;
 * - composição da árvore recursiva.
 *
 * Nenhuma chamada HTTP é feita aqui.
 */

import {
    BookOpen,
} from "lucide-react";
import { FolderTreeToolbar } from "../../ui/FolderTreeToolbar";

import LibraryCatalogTree from "./LibraryCatalogTree";

import type {
    LibraryCatalogItem,
    LibraryFolderTreeNode,
    LibraryTreeNode,
} from "../types/libraries";
import { t } from "../../../i18n/index.ts";


interface LibraryCatalogExplorerProps {
    canCreate: boolean;

    canEdit: boolean;

    canDelete: boolean;

    searchValue: string;

    folderCount: number;

    libraryCount: number;

    loading: boolean;

    nodes: LibraryTreeNode[];

    expandedFolders: Set<number>;

    selectedFolderId: number | null;

    selectedLibraryId: number | null;

    openFolderMenu: number | null;

    openLibraryMenu: number | null;

    onSearchChange: (
        value: string
    ) => void;

    onExpandAll: () => void;

    onCollapseAll: () => void;

    onToggleFolder: (
        folderId: number
    ) => void;

    onSelectFolder: (
        folder: LibraryFolderTreeNode
    ) => void;

    onSelectLibrary: (
        library: LibraryCatalogItem
    ) => void | Promise<void>;

    onReactivateLibrary: (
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
}


function LibraryCatalogExplorer({
    canCreate,
    canEdit,
    canDelete,
    searchValue,
    folderCount,
    libraryCount,
    loading,
    nodes,
    expandedFolders,
    selectedFolderId,
    selectedLibraryId,
    openFolderMenu,
    openLibraryMenu,
    onSearchChange,
    onExpandAll,
    onCollapseAll,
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
}: LibraryCatalogExplorerProps) {
    return (
        <aside className="libraries-explorer">
            <FolderTreeToolbar
                searchLabel={t("Buscar no catálogo de bibliotecas")}
                searchPlaceholder={t("Buscar pastas e bibliotecas...")}
                searchValue={searchValue}
                clearLabel={t("Limpar busca no catálogo")}
                summary={<span>{folderCount === 1 ? t("{n} pasta", { n: folderCount }) : t("{n} pastas", { n: folderCount })} · {libraryCount === 1 ? t("{n} biblioteca", { n: libraryCount }) : t("{n} bibliotecas", { n: libraryCount })}</span>}
                onSearchChange={onSearchChange}
                onExpandAll={onExpandAll}
                onCollapseAll={onCollapseAll}
            />

            <div className="libraries-tree-root">
                <div className="libraries-tree-root-label">
                    <BookOpen
                        size={16}
                        strokeWidth={1.8}
                    />
                    <span>{t("Bibliotecas")}</span>
                </div>

                <div className="libraries-tree-content" role="tree" aria-label={t("Pastas e bibliotecas")}>
                    {loading ? (
                        <div className="libraries-tree-state">
                            {t("Carregando catálogo...")}
                        </div>
                    ) : nodes.length === 0 ? (
                        <div className="libraries-tree-empty">
                            <div className="libraries-tree-empty-icon">
                                <BookOpen
                                    size={20}
                                    strokeWidth={1.6}
                                />
                            </div>

                            <strong>
                                {searchValue
                                    ? t("Nenhum resultado")
                                    : t("Catálogo vazio")}
                            </strong>

                            <span>
                                {searchValue
                                    ? t("Tente outro termo de busca.")
                                    : t("Crie uma pasta ou a primeira biblioteca.")}
                            </span>
                        </div>
                    ) : (
                        <LibraryCatalogTree
                            canCreate={canCreate}
                            canEdit={canEdit}
                            canDelete={canDelete}
                            nodes={nodes}
                            searchValue={searchValue}
                            expandedFolders={expandedFolders}
                            selectedFolderId={selectedFolderId}
                            selectedLibraryId={selectedLibraryId}
                            openFolderMenu={openFolderMenu}
                            openLibraryMenu={openLibraryMenu}
                            onToggleFolder={onToggleFolder}
                            onSelectFolder={onSelectFolder}
                            onSelectLibrary={onSelectLibrary}
                            onOpenFolderMenu={onOpenFolderMenu}
                            onOpenLibraryMenu={onOpenLibraryMenu}
                            onCreateFolder={onCreateFolder}
                            onCreateLibrary={onCreateLibrary}
                            onRenameFolder={onRenameFolder}
                            onMoveFolder={onMoveFolder}
                            onEditLibrary={onEditLibrary}
                            onMoveLibrary={onMoveLibrary}
                            onDeleteFolder={
                                onDeleteFolder
                            }
                            onDeactivateLibrary={
                                onDeactivateLibrary
                            }
                            onReactivateLibrary={
                                onReactivateLibrary
                            }
                        />
                    )}
                </div>
            </div>
        </aside>
    );
}


export default LibraryCatalogExplorer;
