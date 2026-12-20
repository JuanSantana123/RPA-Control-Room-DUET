/**
 * HOOK - SELETOR DE PASTA
 * ========================
 *
 * Centraliza somente o fluxo de seleção/movimentação
 * de destino no catálogo.
 */

import {
    useMemo,
    useState,
} from "react";

import {
    moveLibrary,
    updateLibraryFolder,
} from "../services/librariesApi";

import {
    obterMensagemErro,
} from "../utils/libraryErrors";

import type {
    FolderPickerMode,
    LibraryCatalogItem,
    LibraryFolderTreeNode,
} from "../types/libraries";
import { t } from "../../../i18n/index.ts";
import { useLocale } from "../../../i18n/useLocale.ts";


interface UseLibraryFolderPickerOptions {
    folderDestinationId:
        number | null;

    setFolderDestinationId:
        React.Dispatch<
            React.SetStateAction<
                number | null
            >
        >;

    libraryDestinationId:
        number | null;

    setLibraryDestinationId:
        React.Dispatch<
            React.SetStateAction<
                number | null
            >
        >;

    setLibraryError:
        React.Dispatch<
            React.SetStateAction<string>
        >;

    setLibrarySuccess:
        React.Dispatch<
            React.SetStateAction<string>
        >;

    setExpandedFolders:
        React.Dispatch<
            React.SetStateAction<
                Set<number>
            >
        >;

    carregarBibliotecas:
        () => Promise<void>;

    obterPastasBloqueadas:
        (
            mode:
                FolderPickerMode,

            folder:
                LibraryFolderTreeNode |
                null
        ) => Set<number>;

    closeFolderMenu:
        () => void;

    closeLibraryMenu:
        () => void;
}


export function useLibraryFolderPicker({
    folderDestinationId,
    setFolderDestinationId,
    libraryDestinationId,
    setLibraryDestinationId,
    setLibraryError,
    setLibrarySuccess,
    setExpandedFolders,
    carregarBibliotecas,
    obterPastasBloqueadas,
    closeFolderMenu,
    closeLibraryMenu,
}: UseLibraryFolderPickerOptions) {
    const locale = useLocale();
    const [
        mode,
        setMode,
    ] = useState<
        FolderPickerMode
    >(null);

    const [
        selectedFolderId,
        setSelectedFolderId,
    ] = useState<
        number | null
    >(null);

    const [
        folderItem,
        setFolderItem,
    ] = useState<
        LibraryFolderTreeNode | null
    >(null);

    const [
        libraryItem,
        setLibraryItem,
    ] = useState<
        LibraryCatalogItem | null
    >(null);

    const [
        saving,
        setSaving,
    ] = useState(false);


    const blockedFolderIds =
        useMemo(
            () =>
                obterPastasBloqueadas(
                    mode,
                    folderItem
                ),
            [
                mode,
                folderItem,
                obterPastasBloqueadas,
            ]
        );


    const title = useMemo(
        () => {
            switch (mode) {
                case "folder-create-location":
                    return t("Escolha onde criar a pasta");

                case "folder-move":
                    return t("Mover pasta");

                case "library-create-location":
                    return t("Escolha onde salvar a biblioteca");

                case "library-move":
                    return t("Mover biblioteca");

                default:
                    return t("Selecionar pasta");
            }
        },
        // Os textos saem no idioma atual.
        // eslint-disable-next-line react-hooks/exhaustive-deps
        [mode, locale]
    );


    const description =
        useMemo(
            () => {
                switch (mode) {
                    case "folder-create-location":
                        return t("Selecione a pasta pai. A raiz também é um destino válido.");

                    case "folder-move":
                        return folderItem
                            ? t("Escolha o novo local de “{name}”.", { name: folderItem.name })
                            : t("Escolha o novo local da pasta.");

                    case "library-create-location":
                        return t("Este local organiza a biblioteca no catálogo e não altera o namespace Python.");

                    case "library-move":
                        return libraryItem
                            ? t("Escolha o novo local de “{name}”.", { name: libraryItem.name })
                            : t("Escolha o novo local da biblioteca.");

                    default:
                        return undefined;
                }
            },
            // Os textos saem no idioma atual.
            // eslint-disable-next-line react-hooks/exhaustive-deps
            [mode, folderItem, libraryItem, locale]
        );


    const confirmLabel =
        useMemo(
            () => {
                if (
                    mode ===
                    "folder-move"
                ) {
                    return t("Mover pasta");
                }

                if (
                    mode ===
                    "library-move"
                ) {
                    return t("Mover biblioteca");
                }

                return t("Selecionar");
            },
            // Os textos saem no idioma atual.
            // eslint-disable-next-line react-hooks/exhaustive-deps
            [mode, locale]
        );


    const openFolderCreateLocation =
        () => {
            setSelectedFolderId(
                folderDestinationId
            );

            setFolderItem(null);
            setLibraryItem(null);

            setMode(
                "folder-create-location"
            );
        };


    const openFolderMove = (
        folder:
            LibraryFolderTreeNode
    ) => {
        closeFolderMenu();

        setFolderItem(
            folder
        );

        setLibraryItem(null);

        setSelectedFolderId(
            folder.parent_id
        );

        setMode(
            "folder-move"
        );
    };


    const openLibraryCreateLocation =
        () => {
            setSelectedFolderId(
                libraryDestinationId
            );

            setFolderItem(null);
            setLibraryItem(null);

            setMode(
                "library-create-location"
            );
        };


    const openLibraryMove = (
        library:
            LibraryCatalogItem
    ) => {
        closeLibraryMenu();

        setFolderItem(null);

        setLibraryItem(
            library
        );

        setSelectedFolderId(
            library.folder_id
        );

        setMode(
            "library-move"
        );
    };


    const close = () => {
        if (saving) {
            return;
        }

        setMode(null);
        setFolderItem(null);
        setLibraryItem(null);
        setSelectedFolderId(null);
    };


    const confirm = async () => {
        if (!mode) {
            return;
        }

        if (
            mode ===
            "folder-create-location"
        ) {
            setFolderDestinationId(
                selectedFolderId
            );

            close();

            return;
        }

        if (
            mode ===
            "library-create-location"
        ) {
            setLibraryDestinationId(
                selectedFolderId
            );

            close();

            return;
        }

        try {
            setSaving(true);

            setLibraryError("");
            setLibrarySuccess("");

            if (
                mode ===
                "folder-move"
            ) {
                if (!folderItem) {
                    throw new Error(
                        t("Pasta não identificada.")
                    );
                }

                await updateLibraryFolder(
                    folderItem.id,
                    {
                        parent_id:
                            selectedFolderId,
                    }
                );

                if (
                    selectedFolderId !==
                    null
                ) {
                    setExpandedFolders(
                        (
                            current
                        ) => {
                            const next =
                                new Set(
                                    current
                                );

                            next.add(
                                selectedFolderId
                            );

                            return next;
                        }
                    );
                }

                setLibrarySuccess(
                    t("Pasta movida com sucesso.")
                );

            } else {
                if (!libraryItem) {
                    throw new Error(
                        t("Biblioteca não identificada.")
                    );
                }

                await moveLibrary(
                    libraryItem.id,
                    selectedFolderId
                );

                if (
                    selectedFolderId !==
                    null
                ) {
                    setExpandedFolders(
                        (
                            current
                        ) => {
                            const next =
                                new Set(
                                    current
                                );

                            next.add(
                                selectedFolderId
                            );

                            return next;
                        }
                    );
                }

                setLibrarySuccess(
                    t("Biblioteca movida com sucesso.")
                );
            }

            setMode(null);
            setFolderItem(null);
            setLibraryItem(null);
            setSelectedFolderId(null);

            await carregarBibliotecas();

        } catch (error) {
            console.error(
                "Erro ao mover item do catálogo:",
                error
            );

            setLibraryError(
                obterMensagemErro(
                    error,
                    t("Não foi possível concluir a movimentação.")
                )
            );

        } finally {
            setSaving(false);
        }
    };


    return {
        mode,
        selectedFolderId,
        blockedFolderIds,
        saving,
        title,
        description,
        confirmLabel,

        setSelectedFolderId,

        openFolderCreateLocation,
        openFolderMove,
        openLibraryCreateLocation,
        openLibraryMove,
        close,
        confirm,
    };
}


export default useLibraryFolderPicker;
