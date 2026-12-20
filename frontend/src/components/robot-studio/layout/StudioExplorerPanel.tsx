// ============================================================
// ROBOT STUDIO - TREE UTILITIES
// ============================================================
//
// Utilizado pela composição visual ainda existente nesta página
// para localizar o arquivo correspondente a uma aba aberta.
// ============================================================

import {
    findNodeById,
} from "../../../utils/robotStudioTree";

import type { ReactNode } from "react";
import {
    ChevronDown,
    ChevronRight,
    Download,
    FilePlus2,
    Folder,
    FolderOpen,
    FolderPlus,
    LockKeyhole,
    Pencil,
    Plus,
    Trash2,
    Unlink,
    Upload,
} from "lucide-react";

import type { StudioNode } from "../../../types/robotStudio";
import { fileIcon } from "./robotStudioFiles";
import { styles } from "./robotStudioStyles";
import type {
    CheckoutController,
    LibrariesController,
    LibraryCheckoutController,
    WorkspaceAssetsController,
    WorkspaceController,
} from "./robotStudioControllers";
import { t } from "../../../i18n/index.ts";

type StudioExplorerPanelProps =
    Pick<CheckoutController, "canWriteWorkspace" | "workspaceReadOnlyMessage">
    & Pick<
        WorkspaceController,
        | "workspace"
        | "activeFileId"
        | "expandedFolders"
        | "selectedFolderId"
        | "setSelectedFolderId"
        | "openFile"
        | "createFile"
        | "createFolder"
        | "createFileInFolder"
        | "createFolderInFolder"
        | "renomearItem"
        | "excluirItem"
        | "toggleFolder"
    >
    & Pick<LibrariesController, "abrirGerenciamentoBibliotecas" | "removerBibliotecaDoProjeto">
    & {
        projectName: string;
        libraryCheckout: LibraryCheckoutController;
        workspaceAssets: WorkspaceAssetsController;
        canViewLibraries: boolean;
        canUseLibrary: boolean;
        canCreateLibrary: boolean;
        canWriteSelectedFolder: boolean;
    };

function StudioExplorerPanel({
    projectName,
    workspace,
    activeFileId,
    expandedFolders,
    selectedFolderId,
    setSelectedFolderId,
    openFile,
    createFile,
    createFolder,
    createFileInFolder,
    createFolderInFolder,
    renomearItem,
    excluirItem,
    toggleFolder,
    canWriteWorkspace,
    workspaceReadOnlyMessage,
    libraryCheckout,
    workspaceAssets,
    abrirGerenciamentoBibliotecas,
    removerBibliotecaDoProjeto,
    canViewLibraries,
    canUseLibrary,
    canCreateLibrary,
    canWriteSelectedFolder,
}: StudioExplorerPanelProps) {

    const renderNode = (
        node: StudioNode,
        level = 0
    ): ReactNode => {

        const paddingLeft =
            10 + level * 14;


        // ====================================================
        // PASTA
        // ====================================================

        if (node.type === "folder") {

            const expanded =
                expandedFolders.has(
                    node.id
                );

            const selected =
                selectedFolderId ===
                node.id;

            // O contêiner técnico e o namespace principal possuem
            // responsabilidades diferentes:
            //
            // - _libraries: apenas agrupa Bibliotecas;
            // - _libraries/<namespace>: raiz de uma Biblioteca;
            // - níveis abaixo do namespace: pastas normais editáveis.
            const isLibraryContainer =
                node.id === "_libraries";

            const isLibraryNamespaceRoot =
                /^_libraries\/[^/]+$/.test(node.id);

            const isInsideLibrary =
                node.id.startsWith("_libraries/");

            const displayName =
                node.id === "_libraries"
                    ? t("Bibliotecas")
                    : node.name;

            const libraryNamespace =
                isLibraryNamespaceRoot
                    ? node.id.replace(/^_libraries\//, "")
                    : null;

            const libraryCheckoutState =
                libraryNamespace
                    ? libraryCheckout.getStateForNamespace(
                        libraryNamespace
                    )
                    : null;

            const canWriteNode =
                libraryCheckout.canWritePath(node.id);

            // Check-in do próprio lock continua disponível mesmo se o
            // Checkout do projeto tiver sido removido administrativamente.
            const canToggleLibraryCheckout =
                libraryCheckout.actionLibraryId === null &&
                Boolean(
                    libraryCheckoutState &&
                    (
                        libraryCheckoutState.owns_checkout ||
                        (
                            canWriteWorkspace &&
                            !libraryCheckoutState.checked_out
                        )
                    )
                );


            return (
                <div key={node.id}>

                    <div
                        style={{
                            ...styles.treeItemRow,
                            height:
                                isLibraryNamespaceRoot
                                    ? 38
                                    : 28,

                            background:
                                selected
                                    ? "var(--studio-surface-raised)"
                                    : "transparent",
                        }}
                    >

                        {/* =====================================
                            ÁREA PRINCIPAL DA PASTA
                        ===================================== */}

                        <button
                            type="button"
                            onClick={() => {

                                setSelectedFolderId(
                                    node.id
                                );

                                toggleFolder(
                                    node.id
                                );
                            }}
                            style={{
                                ...styles.treeRowMain,
                                paddingLeft,
                            }}
                        >

                            <span style={styles.treeChevron}>
                                {expanded ? (
                                    <ChevronDown size={14} />
                                ) : (
                                    <ChevronRight size={14} />
                                )}
                            </span>


                            {expanded ? (
                                <FolderOpen
                                    size={15}
                                    strokeWidth={1.7}
                                />
                            ) : (
                                <Folder
                                    size={15}
                                    strokeWidth={1.7}
                                />
                            )}


                            {isLibraryNamespaceRoot ? (
                                <span style={styles.libraryIdentity}>
                                    <span style={styles.libraryName}>
                                        {displayName}
                                    </span>

                                    <span
                                        style={{
                                            ...styles.libraryState,
                                            color:
                                                libraryCheckoutState?.owns_checkout
                                                    ? "var(--studio-accent-hover)"
                                                    : libraryCheckoutState?.checked_out
                                                        ? "var(--studio-warning)"
                                                        : "var(--studio-text-muted)",
                                        }}
                                        title={
                                            libraryCheckoutState?.checked_out
                                                ? libraryCheckoutState.owns_checkout
                                                    ? t("Library em edição por você")
                                                    : t("Library em edição por {user_name}", { user_name: libraryCheckoutState.checkout?.user_name || t("outro usuário") })
                                                : t("Library em modo somente leitura até adquirir Checkout")
                                        }
                                    >
                                        {libraryCheckout.loading && !libraryCheckoutState
                                            ? t("Consultando...")
                                            : libraryCheckoutState?.owns_checkout
                                                ? t("Em edição por você")
                                                : libraryCheckoutState?.checked_out
                                                    ? t("Em edição por {user_name}", { user_name: libraryCheckoutState.checkout?.user_name || t("outro usuário") })
                                                    : t("Somente leitura")}
                                    </span>
                                </span>
                            ) : (
                                <span style={styles.treeLabel}>
                                    {displayName}
                                </span>
                            )}

                        </button>


                        {/* =====================================
                            AÇÕES DA PASTA
                        ===================================== */}

                        {!isLibraryContainer && (
                            <div style={styles.treeItemActions}>

                                {/* ---------------------------------
                                    BIBLIOTECAS: NOVO ARQUIVO
                                   ---------------------------------

                                   A raiz do namespace e qualquer
                                   subpasta interna podem receber
                                   novos arquivos.
                                */}
                                {isInsideLibrary && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            createFileInFolder(
                                                node.id
                                            )
                                        }
                                        disabled={!canWriteNode}
                                        style={{
                                            ...styles.treeActionButton,
                                            opacity:
                                                canWriteNode
                                                    ? 1
                                                    : 0.35,
                                            cursor:
                                                canWriteNode
                                                    ? "pointer"
                                                    : "not-allowed",
                                        }}
                                        title={t("Novo arquivo nesta pasta")}
                                        aria-label={t("Novo arquivo em {name}", { name: node.name })}
                                    >
                                        <FilePlus2
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}


                                {/* ---------------------------------
                                    BIBLIOTECAS: NOVA SUBPASTA
                                   ---------------------------------

                                   Funciona tanto na raiz da
                                   Biblioteca quanto em qualquer
                                   subpasta abaixo dela.
                                */}
                                {isInsideLibrary && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            createFolderInFolder(
                                                node.id
                                            )
                                        }
                                        disabled={!canWriteNode}
                                        style={{
                                            ...styles.treeActionButton,
                                            opacity:
                                                canWriteNode
                                                    ? 1
                                                    : 0.35,
                                            cursor:
                                                canWriteNode
                                                    ? "pointer"
                                                    : "not-allowed",
                                        }}
                                        title={t("Nova pasta dentro desta pasta")}
                                        aria-label={t("Nova pasta em {name}", { name: node.name })}
                                    >
                                        <FolderPlus
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}


                                {/* ---------------------------------
                                    BIBLIOTECAS: UPLOAD DE ARQUIVO
                                   --------------------------------- */}
                                {isInsideLibrary && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            workspaceAssets.requestUpload(
                                                node.id
                                            )
                                        }
                                        disabled={
                                            !canWriteNode ||
                                            workspaceAssets.uploadingFolderPath === node.id
                                        }
                                        style={{
                                            ...styles.treeActionButton,
                                            opacity:
                                                canWriteNode &&
                                                workspaceAssets.uploadingFolderPath !== node.id
                                                    ? 1
                                                    : 0.35,
                                            cursor:
                                                canWriteNode &&
                                                workspaceAssets.uploadingFolderPath !== node.id
                                                    ? "pointer"
                                                    : "not-allowed",
                                        }}
                                        title={
                                            canWriteNode
                                                ? t("Enviar arquivo para esta pasta")
                                                : t("Faça Checkout da Library para enviar arquivos")
                                        }
                                        aria-label={t("Enviar arquivo para {name}", { name: node.name })}
                                    >
                                        <Upload
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}


                                {/* ---------------------------------
                                    BIBLIOTECAS: DOWNLOAD DA PASTA
                                   --------------------------------- */}
                                {isInsideLibrary && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            void workspaceAssets.downloadNode(
                                                node
                                            )
                                        }
                                        disabled={
                                            workspaceAssets.downloadingPath === node.id
                                        }
                                        style={{
                                            ...styles.treeActionButton,
                                            opacity:
                                                workspaceAssets.downloadingPath === node.id
                                                    ? 0.5
                                                    : 1,
                                            cursor:
                                                workspaceAssets.downloadingPath === node.id
                                                    ? "wait"
                                                    : "pointer",
                                        }}
                                        title={t("Baixar pasta como ZIP")}
                                        aria-label={t("Baixar {name}", { name: node.name })}
                                    >
                                        <Download
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}


                                {isLibraryNamespaceRoot && libraryCheckoutState && (
                                    <button
                                        type="button"
                                        onClick={() => {
                                            if (libraryCheckoutState.owns_checkout) {
                                                void libraryCheckout.performCheckin(
                                                    libraryCheckoutState.library_id
                                                );
                                            } else {
                                                void libraryCheckout.performCheckout(
                                                    libraryCheckoutState.library_id
                                                );
                                            }
                                        }}
                                        disabled={!canToggleLibraryCheckout}
                                        style={{
                                            ...styles.treeActionButton,
                                            opacity:
                                                canToggleLibraryCheckout
                                                    ? 1
                                                    : 0.35,
                                            cursor:
                                                canToggleLibraryCheckout
                                                    ? "pointer"
                                                    : "not-allowed",
                                        }}
                                        title={
                                            libraryCheckoutState.owns_checkout
                                                ? t("Fazer Check-in da biblioteca")
                                                : libraryCheckoutState.checked_out
                                                    ? t("Em edição por {user_name}", { user_name: libraryCheckoutState.checkout?.user_name || t("outro usuário") })
                                                    : t("Fazer Checkout da biblioteca")
                                        }
                                        aria-label={
                                            libraryCheckoutState.owns_checkout
                                                ? t("Check-in de {name}", { name: node.name })
                                                : t("Checkout de {name}", { name: node.name })
                                        }
                                    >
                                        <LockKeyhole
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}

                                {/* ---------------------------------
                                    REMOVER LIBRARY DO PROJETO
                                   ---------------------------------

                                   Diferente da lixeira comum:

                                   - não apaga uma pasta arbitrária;
                                   - não exclui a Library global;
                                   - remove oficialmente a dependência
                                     deste AutomationProject.
                                */}
                                {isLibraryNamespaceRoot && (
                                    <button
                                        type="button"
                                        onClick={() =>
                                            removerBibliotecaDoProjeto(
                                                node
                                            )
                                        }
                                        disabled={
                                            !canWriteWorkspace ||
                                            !canUseLibrary
                                        }
                                        style={{
                                            ...styles.treeActionButton,

                                            opacity:
                                                canWriteWorkspace &&
                                                canUseLibrary
                                                    ? 1
                                                    : 0.35,

                                            cursor:
                                                canWriteWorkspace &&
                                                canUseLibrary
                                                    ? "pointer"
                                                    : "not-allowed",
                                        }}
                                        title={t("Remover biblioteca do projeto")}
                                        aria-label={t("Remover {name} do projeto", { name: node.name })}
                                    >
                                        <Unlink
                                            size={13}
                                            strokeWidth={1.8}
                                        />
                                    </button>
                                )}

                                {/* A raiz da Biblioteca não pode ser
                                    renomeada ou excluída diretamente
                                    pelo Explorer. Isso continua sendo
                                    responsabilidade da gestão da Library.

                                    Subpastas internas seguem editáveis. */}
                                {!isLibraryNamespaceRoot && (
                                    <>
                                        <button
                                            type="button"
                                            onClick={() =>
                                                renomearItem(
                                                    node
                                                )
                                            }
                                            disabled={!canWriteNode}
                                            style={{
                                                ...styles.treeActionButton,
                                                opacity:
                                                    canWriteNode
                                                        ? 1
                                                        : 0.35,
                                                cursor:
                                                    canWriteNode
                                                        ? "pointer"
                                                        : "not-allowed",
                                            }}
                                            title={t("Renomear pasta")}
                                            aria-label={t("Renomear {name}", { name: node.name })}
                                        >
                                            <Pencil
                                                size={13}
                                                strokeWidth={1.8}
                                            />
                                        </button>

                                        <button
                                            type="button"
                                            onClick={() =>
                                                excluirItem(
                                                    node
                                                )
                                            }
                                            disabled={!canWriteNode}
                                            style={{
                                                ...styles.treeActionButton,
                                                opacity:
                                                    canWriteNode
                                                        ? 1
                                                        : 0.35,
                                                cursor:
                                                    canWriteNode
                                                        ? "pointer"
                                                        : "not-allowed",
                                            }}
                                            title={t("Excluir pasta")}
                                            aria-label={t("Excluir {name}", { name: node.name })}
                                        >
                                            <Trash2
                                                size={13}
                                                strokeWidth={1.8}
                                            />
                                        </button>
                                    </>
                                )}

                            </div>
                        )}

                    </div>


                    {/* =========================================
                        FILHOS
                    ========================================= */}

                    {expanded &&
                        node.children?.map(
                            (child) =>
                                renderNode(
                                    child,
                                    level + 1
                                )
                        )}

                </div>
            );
        }


        // ====================================================
        // ARQUIVO
        // ====================================================

        const active =
            activeFileId ===
            node.id;

        const canWriteNode =
            libraryCheckout.canWritePath(node.id);

        const isLibraryFile =
            node.id.startsWith(
                "_libraries/"
            );


        return (

            <div
                key={node.id}
                style={{
                    ...styles.treeItemRow,

                    background:
                        active
                            ? "var(--studio-border)"
                            : "transparent",
                }}
            >

                {/* =============================================
                    ÁREA PRINCIPAL DO ARQUIVO
                ============================================= */}

                <button
                    type="button"
                    onClick={() =>
                        openFile(
                            node
                        )
                    }
                    style={{
                        ...styles.treeRowMain,

                        paddingLeft:
                            paddingLeft + 20,
                    }}
                >

                    <span style={styles.fileIcon}>
                        {fileIcon(
                            node.name
                        )}
                    </span>


                    <span style={styles.treeLabel}>
                        {node.name}
                    </span>

                </button>


                {/* =============================================
                    AÇÕES DO ARQUIVO
                ============================================= */}

                {(

                    <div style={styles.treeItemActions}>

                        {isLibraryFile && (
                            <button
                                type="button"
                                onClick={() =>
                                    void workspaceAssets.downloadNode(
                                        node
                                    )
                                }
                                disabled={
                                    workspaceAssets.downloadingPath === node.id
                                }
                                style={{
                                    ...styles.treeActionButton,
                                    opacity:
                                        workspaceAssets.downloadingPath === node.id
                                            ? 0.5
                                            : 1,
                                    cursor:
                                        workspaceAssets.downloadingPath === node.id
                                            ? "wait"
                                            : "pointer",
                                }}
                                title={t("Baixar arquivo")}
                                aria-label={t("Baixar {name}", { name: node.name })}
                            >
                                <Download
                                    size={13}
                                    strokeWidth={1.8}
                                />
                            </button>
                        )}


                        <button
                            type="button"
                            onClick={() =>
                                renomearItem(
                                    node
                                )
                            }
                            disabled={!canWriteNode}

                            style={{
                                ...styles.treeActionButton,

                                opacity:
                                    canWriteNode
                                        ? 1
                                        : 0.35,

                                cursor:
                                    canWriteNode
                                        ? "pointer"
                                        : "not-allowed",
                            }}
                            title={t("Renomear arquivo")}
                            aria-label={t("Renomear {name}", { name: node.name })}
                        >
                            <Pencil
                                size={13}
                                strokeWidth={1.8}
                            />
                        </button>


                        <button
                            type="button"
                            onClick={() =>
                                excluirItem(
                                    node
                                )
                            }
                            disabled={!canWriteNode}

                            style={{
                                ...styles.treeActionButton,

                                opacity:
                                    canWriteNode
                                        ? 1
                                        : 0.35,

                                cursor:
                                    canWriteNode
                                        ? "pointer"
                                        : "not-allowed",
                            }}
                            title={t("Excluir arquivo")}
                            aria-label={t("Excluir {name}", { name: node.name })}
                        >
                            <Trash2
                                size={13}
                                strokeWidth={1.8}
                            />
                        </button>

                    </div>
                )}

            </div>
        );
    };

    return (
        <>
            {/* =============================================
                EXPLORER
            ============================================= */}
            <aside className="robot-studio__explorer" style={styles.sidebar}>
                <div style={styles.sidebarHeader}>
                    <span>{t("EXPLORER")}</span>

                    <div style={styles.sidebarActions}>
                        <button
                            type="button"
                            onClick={abrirGerenciamentoBibliotecas}
                            disabled={
                                !canWriteWorkspace ||
                                (
                                    !canCreateLibrary &&
                                    !(
                                        canViewLibraries &&
                                        canUseLibrary
                                    )
                                )
                            }
                            style={{
                                ...styles.libraryCreateButton,

                                opacity:
                                    canWriteWorkspace &&
                                    (
                                        canCreateLibrary ||
                                        (
                                            canViewLibraries &&
                                            canUseLibrary
                                        )
                                    )
                                        ? 1
                                        : 0.4,

                                cursor:
                                    canWriteWorkspace &&
                                    (
                                        canCreateLibrary ||
                                        (
                                            canViewLibraries &&
                                            canUseLibrary
                                        )
                                    )
                                        ? "pointer"
                                        : "not-allowed",
                            }}
                            title={
                                canWriteWorkspace
                                    ? t("Gerenciar bibliotecas do projeto")
                                    : workspaceReadOnlyMessage
                            }
                            aria-label={t("Gerenciar bibliotecas")}
                        >
                            <Plus size={13} />
                            <span>{t("Lib")}</span>
                        </button>

                        <button
                            type="button"
                            onClick={createFile}

                            // Sem Checkout, não permite criar.
                            disabled={!canWriteSelectedFolder}

                            style={{
                                ...styles.smallIconButton,
                                opacity:
                                    canWriteSelectedFolder
                                        ? 1
                                        : 0.4,
                                cursor:
                                    canWriteSelectedFolder
                                        ? "pointer"
                                        : "not-allowed",
                            }}

                            title={
                                canWriteWorkspace
                                    ? t("Novo arquivo")
                                    : workspaceReadOnlyMessage
                            }

                            aria-label={t("Novo arquivo")}
                        >
                            <FilePlus2 size={15} />
                        </button>

                        <button
                            type="button"
                            onClick={createFolder}

                            // Sem Checkout, não permite criar.
                            disabled={!canWriteSelectedFolder}

                            style={{
                                ...styles.smallIconButton,
                                opacity:
                                    canWriteSelectedFolder
                                        ? 1
                                        : 0.4,
                                cursor:
                                    canWriteSelectedFolder
                                        ? "pointer"
                                        : "not-allowed",
                            }}

                            title={
                                canWriteWorkspace
                                    ? t("Nova pasta")
                                    : workspaceReadOnlyMessage
                            }

                            aria-label={t("Nova pasta")}
                        >
                            <FolderPlus size={15} />
                        </button>
                    </div>
                </div>

                <button
                    type="button"
                    onClick={() => setSelectedFolderId(null)}
                    style={{
                        ...styles.projectRoot,
                        background:
                            selectedFolderId === null
                                ? "var(--studio-surface-raised)"
                                : "transparent",
                    }}
                >
                    <ChevronDown size={14} />
                    <FolderOpen size={16} />
                    <strong>{projectName}</strong>
                </button>

                <div style={styles.tree}>
                    {workspace.map((node) =>
                        renderNode(node)
                    )}
                </div>

                <div style={styles.sidebarFooter}>
                    <span>{t("Destino de criação:")}</span>
                    <strong>
                        {selectedFolderId
                            ? findNodeById(
                                workspace,
                                selectedFolderId
                            )?.name || t("Pasta")
                            : t("Raiz")}
                    </strong>
                </div>
            </aside>
        </>
    );
}

export default StudioExplorerPanel;
