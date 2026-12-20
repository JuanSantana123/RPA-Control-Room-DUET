// ============================================================
// SAVANNAZ CORE - VAULT - FOLDERS HOOK
// ============================================================
//
// Hook responsável pelo gerenciamento das pastas do Vault.
//
// Responsabilidade:
// - carregar a árvore de pastas;
// - controlar pasta selecionada;
// - controlar formulário de nova pasta;
// - criar pasta;
// - excluir pasta;
// - selecionar pasta.
//
// Integrações:
// - GET    /vault/folders
// - POST   /vault/folders
// - DELETE /vault/folders/{folder_id}
//
// Este hook NÃO:
// - carrega credenciais;
// - cria credenciais;
// - edita credenciais;
// - renderiza a árvore.
//
// A página conecta a seleção de pasta ao hook de credenciais.
// ============================================================

import {
    useCallback,
    useEffect,
    useState,
} from "react";

import api
    from "../../services/api";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { useInteraction } from "../../context/useInteraction";

import type {
    VaultFolder,
} from "../../types/vault";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface UseVaultFoldersProps {
    setError:
        (message: string) => void;

    setSuccessMessage:
        (message: string) => void;

    onFolderSelected:
        (folder: VaultFolder) => void;

    onSelectedFolderDeleted:
        () => void;
}


// ============================================================
// HOOK
// ============================================================

export function useVaultFolders({
    setError,
    setSuccessMessage,
    onFolderSelected,
    onSelectedFolderDeleted,
}: UseVaultFoldersProps) {

    const { confirm } = useInteraction();

    // ========================================================
    // ÁRVORE / SELEÇÃO
    // ========================================================

    const [
        folders,
        setFolders,
    ] = useState<VaultFolder[]>([]);


    const [
        selectedFolder,
        setSelectedFolder,
    ] = useState<VaultFolder | null>(
        null
    );


    const [
        loadingFolders,
        setLoadingFolders,
    ] = useState(true);


    // ========================================================
    // NOVA PASTA
    // ========================================================

    const [
        showNewFolderForm,
        setShowNewFolderForm,
    ] = useState(false);


    const [
        newFolderName,
        setNewFolderName,
    ] = useState("");


    const [
        newFolderParentId,
        setNewFolderParentId,
    ] = useState<number | null>(
        null
    );


    const [
        creatingFolder,
        setCreatingFolder,
    ] = useState(false);


    // ========================================================
    // CARREGAR PASTAS
    // ========================================================

    const carregarPastas =
        useCallback(
            async () => {

                try {

                    setLoadingFolders(true);
                    setError("");


                    const response =
                        await api.get(
                            "/vault/folders"
                        );


                    setFolders(
                        response.data.folders ||
                        []
                    );

                } catch (err) {

                    console.error(
                        "Erro ao buscar pastas do Vault:",
                        err
                    );


                    setError(
                        t("Não foi possível carregar as pastas do Vault.")
                    );

                } finally {

                    setLoadingFolders(false);
                }
            },
            [
                setError,
            ]
        );


    // ========================================================
    // CARGA INICIAL
    // ========================================================

    useEffect(() => {

        const initialLoad = window.setTimeout(
            carregarPastas,
            0
        );

        return () => window.clearTimeout(initialLoad);

    }, [
        carregarPastas,
    ]);


    // ========================================================
    // ABRIR NOVA PASTA NA RAIZ
    // ========================================================

    const abrirNovaPasta =
        () => {

            setShowNewFolderForm(true);
            setError("");
        };


    // ========================================================
    // ABRIR NOVA SUBPASTA
    // ========================================================

    const abrirNovaSubpasta =
        (
            folder: VaultFolder
        ) => {

            setShowNewFolderForm(true);

            setNewFolderParentId(
                folder.id
            );

            setError("");
            setSuccessMessage("");
        };


    // ========================================================
    // CANCELAR NOVA PASTA
    // ========================================================

    const cancelarNovaPasta =
        () => {

            setShowNewFolderForm(false);
            setNewFolderName("");
            setNewFolderParentId(null);
            setError("");
        };


    // ========================================================
    // CRIAR PASTA
    // ========================================================

    const criarPasta =
        async () => {

            if (
                !newFolderName.trim()
            ) {

                setError(
                    t("Informe o nome da pasta.")
                );

                return;
            }


            try {

                setCreatingFolder(true);
                setError("");


                const response =
                    await api.post(
                        "/vault/folders",
                        {
                            name:
                                newFolderName.trim(),

                            parent_id:
                                newFolderParentId,
                        }
                    );


                if (
                    response.data.status !==
                    "success"
                ) {

                    setError(
                        response.data.message ||
                        t("Não foi possível criar a pasta.")
                    );

                    return;
                }


                setSuccessMessage(
                    t("Pasta \"{newFolderName}\" criada com sucesso.", { newFolderName: newFolderName.trim() })
                );


                setShowNewFolderForm(false);
                setNewFolderName("");
                setNewFolderParentId(null);


                await carregarPastas();

            } catch (err) {

                console.error(
                    "Erro ao criar pasta:",
                    err
                );


                setError(getApiErrorMessage(err, t("Não foi possível criar a pasta.")));

            } finally {

                setCreatingFolder(false);
            }
        };


    // ========================================================
    // SELECIONAR PASTA
    // ========================================================

    const selecionarPasta =
        (
            folder: VaultFolder
        ) => {

            setSelectedFolder(
                folder
            );

            setError("");


            // A página utiliza este callback para carregar
            // as credenciais e fechar o formulário de criação.
            onFolderSelected(
                folder
            );
        };


    // ========================================================
    // EXCLUIR PASTA
    // ========================================================

    const excluirPasta =
        async (
            folder: VaultFolder
        ) => {

            const confirmar = await confirm({
                title: t("Excluir a pasta “{name}”?", { name: folder.name }),
                description: t("A pasta será removida da organização do Vault."),
                detail: t("Credenciais ou subpastas existentes podem bloquear esta operação para proteger dados sensíveis."),
                confirmLabel: t("Excluir pasta"),
                tone: "danger",
            });


            if (!confirmar) {
                return;
            }


            try {

                setError("");
                setSuccessMessage("");


                const response =
                    await api.delete(
                        `/vault/folders/${folder.id}`
                    );


                if (
                    response.data?.status !==
                    "success"
                ) {

                    setError(
                        response.data?.message ||
                        t("Não foi possível excluir a pasta.")
                    );

                    return;
                }


                setSuccessMessage(
                    t("Pasta \"{name}\" excluída com sucesso.", { name: folder.name })
                );


                if (
                    selectedFolder?.id ===
                    folder.id
                ) {

                    setSelectedFolder(
                        null
                    );

                    onSelectedFolderDeleted();
                }


                await carregarPastas();

            } catch (error) {

                console.error(
                    "Erro ao excluir pasta:",
                    error
                );


                setError(getApiErrorMessage(error, t("Erro ao excluir a pasta.")));
            }
        };


    // ========================================================
    // CONTRATO PÚBLICO
    // ========================================================

    return {
        folders,
        selectedFolder,
        loadingFolders,

        showNewFolderForm,
        newFolderName,
        setNewFolderName,

        newFolderParentId,
        setNewFolderParentId,

        creatingFolder,

        abrirNovaPasta,
        abrirNovaSubpasta,
        cancelarNovaPasta,

        criarPasta,
        selecionarPasta,
        excluirPasta,
    };
}
