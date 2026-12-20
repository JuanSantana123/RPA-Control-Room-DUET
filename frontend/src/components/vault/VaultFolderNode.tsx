// ============================================================
// SAVANNAZ CORE - VAULT - FOLDER NODE
// ============================================================
//
// Representa um nó da árvore hierárquica do Vault.
//
// Responsabilidade:
// - apresentar uma pasta;
// - permitir seleção;
// - permitir criação de subpasta;
// - permitir exclusão;
// - renderizar recursivamente seus filhos.
//
// Este componente NÃO:
// - executa chamadas HTTP;
// - mantém a pasta selecionada;
// - cria ou exclui pastas diretamente.
// ============================================================

import type {
    VaultFolder,
} from "../../types/vault";
import { Folder, FolderPlus } from "lucide-react";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface VaultFolderNodeProps {
    folder:
        VaultFolder;

    selectedFolder:
        VaultFolder | null;

    canCreate: boolean;
    canDelete: boolean;

    onSelect:
        (folder: VaultFolder) => void;

    onNewSubfolder:
        (folder: VaultFolder) => void;

    onDelete:
        (folder: VaultFolder) =>
            void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function VaultFolderNode({
    folder,
    selectedFolder,
    canCreate,
    canDelete,
    onSelect,
    onNewSubfolder,
    onDelete,
}: VaultFolderNodeProps) {

    return (
        <div className="vault-folder-item">

            {/* ==================================================
                LINHA DA PASTA
                ================================================== */}

            <div className="vault-folder-row">

                <button
                    type="button"
                    onClick={() =>
                        onSelect(
                            folder
                        )
                    }
                    className={
                        `vault-folder-select-button ${
                            selectedFolder?.id ===
                            folder.id
                                ? "selected"
                                : ""
                        }`
                    }
                    aria-pressed={selectedFolder?.id === folder.id}
                >
                    <Folder size={16} strokeWidth={1.8} aria-hidden="true" />
                    <span>{folder.name}</span>
                </button>


                {canCreate && (
                    <button
                        type="button"
                        className="vault-folder-action-button"
                        onClick={() => onNewSubfolder(folder)}
                    >
                        <FolderPlus size={14} strokeWidth={1.9} aria-hidden="true" />
                        {t("Subpasta")}
                    </button>
                )}


                {canDelete && (
                    <button
                        type="button"
                        className="vault-folder-action-button"
                        onClick={() => onDelete(folder)}
                    >
                        {t("Excluir")}
                    </button>
                )}

            </div>


            {/* ==================================================
                SUBPASTAS
                ================================================== */}

            {folder.children &&
                folder.children.length > 0 && (

                    <>
                        {folder.children.map(
                            (childFolder) => (

                                <VaultFolderNode
                                    key={
                                        childFolder.id
                                    }
                                    folder={
                                        childFolder
                                    }
                                    selectedFolder={
                                        selectedFolder
                                    }
                                    canCreate={canCreate}
                                    canDelete={canDelete}
                                    onSelect={
                                        onSelect
                                    }
                                    onNewSubfolder={
                                        onNewSubfolder
                                    }
                                    onDelete={
                                        onDelete
                                    }
                                />

                            )
                        )}
                    </>

                )}

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default VaultFolderNode;
