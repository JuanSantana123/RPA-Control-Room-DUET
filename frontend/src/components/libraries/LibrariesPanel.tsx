import {
    useEffect,
    useState,
} from "react";

// Componentes visuais do módulo.
import LibraryFolderPicker from "./LibraryFolderPicker";
import ImportLibraryModal from "./ImportLibraryModal";
import LibraryCatalogHeader from "./catalog/LibraryCatalogHeader";
import LibraryCatalogExplorer from "./catalog/LibraryCatalogExplorer";
import LibraryDetailsPanel from "./details/LibraryDetailsPanel";
import LibraryEditorModal from "./modals/LibraryEditorModal";
import LibraryConfirmationModal from "./modals/LibraryConfirmationModal";
import { useAuth } from "../../context/useAuth";
import {
    FolderEditorDialog,
    type FolderDestinationOption,
} from "../ui/FolderEditorDialog";

// Hooks separados por responsabilidade.
import useLibrariesCatalog from "./hooks/useLibrariesCatalog";
import useLibraryFolderEditor from "./hooks/useLibraryFolderEditor";
import useLibraryEditor from "./hooks/useLibraryEditor";
import useLibraryImport from "./hooks/useLibraryImport";
import useLibraryFolderPicker from "./hooks/useLibraryFolderPicker";
import useLibraryDestructiveActions from "./hooks/useLibraryDestructiveActions";
import useLibraryReactivate from "./hooks/useLibraryReactivate";

import type {
    LibraryCatalogItem,
    LibraryFolderOption,
    LibraryFolderTreeNode,
    LibraryTreeNode,
} from "./types/libraries";

import "./LibrariesPanel.css";
import { t } from "../../i18n/index.ts";

function collectFolderIds(nodes: LibraryTreeNode[]): Set<number> {
    const ids = new Set<number>();
    const visit = (items: LibraryTreeNode[]) => items.forEach((item) => {
        if (item.type !== "folder") return;
        ids.add(item.id);
        visit(item.children);
    });
    visit(nodes);
    return ids;
}

function collectFolderPath(nodes: LibraryTreeNode[], targetId: number | null): Set<number> {
    if (targetId === null) return new Set<number>();
    const find = (items: LibraryTreeNode[], path: number[]): number[] | null => {
        for (const item of items) {
            if (item.type !== "folder") continue;
            const nextPath = [...path, item.id];
            if (item.id === targetId) return nextPath;
            const nested = find(item.children, nextPath);
            if (nested) return nested;
        }
        return null;
    };
    return new Set(find(nodes, []) ?? []);
}

function flattenFolderOptions(
    folders: LibraryFolderOption[],
    depth = 0,
    path: string[] = [],
): FolderDestinationOption[] {
    return folders.flatMap((folder) => {
        const currentPath = [...path, folder.name];
        return [
            {
                id: folder.id,
                name: folder.name,
                depth,
                path: currentPath,
            },
            ...flattenFolderOptions(folder.children, depth + 1, currentPath),
        ];
    });
}


// ============================================================
// COMPONENTE PRINCIPAL
// ============================================================

function LibrariesPanel() {
    const { can } = useAuth();
    const canCreate = can("Libraries:create");
    const canEdit = can("Libraries:edit");
    const canDelete = can("Libraries:delete");
    const readOnly = !canCreate && !canEdit && !canDelete;
    // ========================================================
    // CATÁLOGO
    // ========================================================

    const {
        libraryTree,
        catalogView,
        libraryFolderCount,
        libraryCount,
        loadingLibraries,
        libraryError,
        librarySuccess,
        librarySearch,
        expandedFolders,
        selectedFolder,
        selectedLibrary,
        versions,
        loadingVersions,
        folderOptions,
        visibleTree,
        selectedFolderPath,
        selectedLibraryPath,

        setLibraryError,
        setLibrarySuccess,
        setLibrarySearch,
        setExpandedFolders,
        setSelectedFolder,
        setSelectedLibrary,
        setVersions,

        carregarBibliotecas,
        carregarVersoes,
        alterarCatalogView,
        selecionarPasta:
            selecionarPastaCatalogo,

        selecionarLibrary:
            selecionarLibraryCatalogo,

        alternarPasta,
        obterPastasBloqueadas,
    } = useLibrariesCatalog();


    // ========================================================
    // MENUS CONTEXTUAIS
    // ========================================================

    const [
        openFolderMenu,
        setOpenFolderMenu,
    ] = useState<
        number | null
    >(null);

    const [
        openLibraryMenu,
        setOpenLibraryMenu,
    ] = useState<
        number | null
    >(null);


    const closeFolderMenu = () => {
        setOpenFolderMenu(null);
    };


    const closeLibraryMenu = () => {
        setOpenLibraryMenu(null);
    };


    // ========================================================
    // EDITOR DE PASTA
    // ========================================================

    const folderEditor =
        useLibraryFolderEditor({
            libraryTree,
            setLibraryError,
            setLibrarySuccess,
            setExpandedFolders,
            carregarBibliotecas,
            closeFolderMenu,
        });


    // ========================================================
    // EDITOR DE LIBRARY
    // ========================================================

    const libraryEditor =
        useLibraryEditor({
            libraryTree,
            setLibraryError,
            setLibrarySuccess,
            setExpandedFolders,
            setSelectedFolder,
            setSelectedLibrary,
            carregarBibliotecas,
            closeFolderMenu,
            closeLibraryMenu,
        });


    // ========================================================
    // IMPORTAÇÃO STANDALONE
    // ========================================================

    const libraryImport =
        useLibraryImport({
            setLibraryError,
            setLibrarySuccess,
            setExpandedFolders,
            setSelectedFolder,
            setSelectedLibrary,
            carregarBibliotecas,
            carregarVersoes,
            closeFolderMenu,
            closeLibraryMenu,
        });


    // ========================================================
    // SELETOR / MOVIMENTAÇÃO
    // ========================================================

    const folderPicker =
        useLibraryFolderPicker({
            folderDestinationId:
                folderEditor.destinationId,

            setFolderDestinationId:
                folderEditor.setDestinationId,

            libraryDestinationId:
                libraryEditor.destinationId,

            setLibraryDestinationId:
                libraryEditor.setDestinationId,

            setLibraryError,
            setLibrarySuccess,
            setExpandedFolders,
            carregarBibliotecas,
            obterPastasBloqueadas,
            closeFolderMenu,
            closeLibraryMenu,
        });


    // ========================================================
    // AÇÕES DESTRUTIVAS
    // ========================================================

    const destructiveActions =
        useLibraryDestructiveActions({
            selectedFolder,
            selectedLibrary,
            setSelectedFolder,
            setSelectedLibrary,
            setVersions,
            setLibraryError,
            setLibrarySuccess,
            carregarBibliotecas,
            closeFolderMenu,
            closeLibraryMenu,
        });



    // ========================================================
    // REATIVAÇÃO DE LIBRARY
    // ========================================================

    const libraryReactivate =
        useLibraryReactivate({
            setSelectedFolder,
            setSelectedLibrary,
            setLibraryError,
            setLibrarySuccess,
            carregarBibliotecas,
            carregarVersoes,
            closeLibraryMenu,
        });

    // ========================================================
    // PRIMEIRO CARREGAMENTO
    // ========================================================

    useEffect(() => {
        void carregarBibliotecas();
    }, [
        carregarBibliotecas,
    ]);


    // ========================================================
    // SELEÇÃO
    // ========================================================

    const selecionarPasta = (
        folder:
            LibraryFolderTreeNode
    ) => {
        selecionarPastaCatalogo(
            folder
        );

        closeFolderMenu();
        closeLibraryMenu();
    };


    const selecionarLibrary =
        async (
            library:
                LibraryCatalogItem
        ) => {
            closeFolderMenu();
            closeLibraryMenu();

            await selecionarLibraryCatalogo(
                library
            );
        };


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div
            className="libraries-module"
            onClick={() => {
                closeFolderMenu();
                closeLibraryMenu();
            }}
        >
            <section className="content-panel libraries-catalog-panel">
                <LibraryCatalogHeader
                    loading={
                        loadingLibraries
                    }
                    error={
                        libraryError
                    }
                    success={
                        librarySuccess
                    }

                    catalogView={
                        catalogView
                    }
                    readOnly={readOnly}

                    onCatalogViewChange={
                        alterarCatalogView
                    }
                    onRefresh={
                        carregarBibliotecas
                    }
                    onCreateFolder={() =>
                        folderEditor.openCreate(
                            null
                        )
                    }
                    onImportLibrary={() =>
                        libraryImport.openImport(
                            null
                        )
                    }
                    onCreateLibrary={() =>
                        libraryEditor.openCreate(
                            null
                        )
                    }
                    onClearError={() =>
                        setLibraryError("")
                    }
                    onClearSuccess={() =>
                        setLibrarySuccess("")
                    }
                />

                <div className="libraries-workspace">
                    <LibraryCatalogExplorer
                        canCreate={canCreate}
                        canEdit={canEdit}
                        canDelete={canDelete}
                        searchValue={
                            librarySearch
                        }
                        folderCount={
                            libraryFolderCount
                        }
                        libraryCount={
                            libraryCount
                        }
                        loading={
                            loadingLibraries
                        }
                        nodes={
                            visibleTree
                        }
                        expandedFolders={
                            expandedFolders
                        }
                        selectedFolderId={
                            selectedFolder?.id ??
                            null
                        }
                        selectedLibraryId={
                            selectedLibrary?.id ??
                            null
                        }
                        openFolderMenu={
                            openFolderMenu
                        }
                        openLibraryMenu={
                            openLibraryMenu
                        }
                        onSearchChange={
                            setLibrarySearch
                        }
                        onExpandAll={() =>
                            setExpandedFolders(
                                collectFolderIds(libraryTree)
                            )
                        }
                        onCollapseAll={() =>
                            setExpandedFolders(
                                collectFolderPath(
                                    libraryTree,
                                    selectedFolder?.id ?? selectedLibrary?.folder_id ?? null,
                                )
                            )
                        }
                        onToggleFolder={
                            alternarPasta
                        }
                        onSelectFolder={
                            selecionarPasta
                        }
                        onSelectLibrary={
                            selecionarLibrary
                        }
                        onOpenFolderMenu={
                            setOpenFolderMenu
                        }
                        onOpenLibraryMenu={
                            setOpenLibraryMenu
                        }
                        onCreateFolder={
                            folderEditor.openCreate
                        }
                        onCreateLibrary={
                            libraryEditor.openCreate
                        }
                        onRenameFolder={
                            folderEditor.openRename
                        }
                        onMoveFolder={
                            folderPicker.openFolderMove
                        }
                        onEditLibrary={
                            libraryEditor.openEdit
                        }
                        onMoveLibrary={
                            folderPicker.openLibraryMove
                        }
                        onDeleteFolder={
                            destructiveActions.requestDeleteFolder
                        }
                        onDeactivateLibrary={
                            destructiveActions.requestDeactivateLibrary
                        }

                        onReactivateLibrary={
                            libraryReactivate.reactivate
                        }
                    />

                    <LibraryDetailsPanel
                        canCreate={canCreate}
                        canEdit={canEdit}
                        selectedLibrary={
                            selectedLibrary
                        }
                        selectedFolder={
                            selectedFolder
                        }
                        selectedLibraryPath={
                            selectedLibraryPath
                        }
                        selectedFolderPath={
                            selectedFolderPath
                        }
                        versions={
                            versions
                        }
                        loadingVersions={
                            loadingVersions
                        }
                        onMoveLibrary={
                            folderPicker.openLibraryMove
                        }
                        onEditLibrary={
                            libraryEditor.openEdit
                        }
                        onCreateFolder={
                            folderEditor.openCreate
                        }
                        onImportLibrary={
                            libraryImport.openImport
                        }
                        onCreateLibrary={
                            libraryEditor.openCreate
                        }
                    />
                </div>
            </section>


            {folderEditor.mode && (
                <FolderEditorDialog
                    idPrefix="library-folder-editor"
                    mode={folderEditor.mode}
                    eyebrow={t("Organização do catálogo")}
                    rootLabel={t("Bibliotecas")}
                    name={folderEditor.name}
                    parentId={folderEditor.destinationId}
                    options={flattenFolderOptions(folderOptions)}
                    busy={folderEditor.saving}
                    placeholder={t("Ex.: Integrações")}
                    onNameChange={folderEditor.setName}
                    onParentChange={folderEditor.setDestinationId}
                    onCancel={folderEditor.close}
                    onSubmit={() => void folderEditor.save()}
                />
            )}


            <LibraryEditorModal
                mode={
                    libraryEditor.mode
                }
                name={
                    libraryEditor.name
                }
                importName={
                    libraryEditor.importName
                }
                description={
                    libraryEditor.description
                }
                destinationLabel={
                    libraryEditor.destinationLabel
                }
                busy={
                    libraryEditor.saving
                }
                onNameChange={
                    libraryEditor.setName
                }
                onImportNameChange={
                    libraryEditor.setImportName
                }
                onDescriptionChange={
                    libraryEditor.setDescription
                }
                onChangeLocation={
                    folderPicker.openLibraryCreateLocation
                }
                onCancel={
                    libraryEditor.close
                }
                onSave={
                    libraryEditor.save
                }
            />


            <ImportLibraryModal
                open={
                    libraryImport.open
                }
                folders={
                    folderOptions
                }
                initialFolderId={
                    libraryImport.destinationId
                }
                busy={
                    libraryImport.importing
                }
                error={
                    libraryImport.open
                        ? libraryError
                        : ""
                }
                onCancel={
                    libraryImport.closeImport
                }
                onImport={
                    libraryImport.importLibrary
                }
            />


            <LibraryFolderPicker
                open={
                    folderPicker.mode !==
                    null
                }
                title={
                    folderPicker.title
                }
                description={
                    folderPicker.description
                }
                folders={
                    folderOptions
                }
                selectedFolderId={
                    folderPicker.selectedFolderId
                }
                disabledFolderIds={
                    folderPicker.blockedFolderIds
                }
                busy={
                    folderPicker.saving
                }
                confirmLabel={
                    folderPicker.confirmLabel
                }
                onChange={
                    folderPicker.setSelectedFolderId
                }
                onCancel={
                    folderPicker.close
                }
                onConfirm={() =>
                    void folderPicker.confirm()
                }
            />


            <LibraryConfirmationModal
                confirmation={
                    destructiveActions.confirmation
                }
                busy={
                    destructiveActions.confirming
                }
                onCancel={
                    destructiveActions.cancel
                }
                onConfirm={
                    destructiveActions.confirm
                }
            />
        </div>
    );
}


export default LibrariesPanel;
