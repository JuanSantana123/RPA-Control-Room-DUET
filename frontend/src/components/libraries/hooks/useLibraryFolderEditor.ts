/**
 * HOOK - EDITOR DE PASTA
 * =======================
 *
 * Responsável somente pelo fluxo de:
 * - criar pasta;
 * - renomear pasta;
 * - estado do formulário;
 * - persistência da pasta.
 */

import {
    useMemo,
    useState,
} from "react";

import {
    createLibraryFolder,
    updateLibraryFolder,
} from "../services/librariesApi";

import {
    encontrarCaminhoPasta,
} from "../utils/libraryTree";

import {
    obterMensagemErro,
} from "../utils/libraryErrors";

import type {
    FolderEditorMode,
    LibraryFolderTreeNode,
    LibraryTreeNode,
} from "../types/libraries";
import { t } from "../../../i18n/index.ts";
import { useLocale } from "../../../i18n/useLocale.ts";


interface UseLibraryFolderEditorOptions {
    libraryTree:
        LibraryTreeNode[];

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

    closeFolderMenu:
        () => void;
}


export function useLibraryFolderEditor({
    libraryTree,
    setLibraryError,
    setLibrarySuccess,
    setExpandedFolders,
    carregarBibliotecas,
    closeFolderMenu,
}: UseLibraryFolderEditorOptions) {
    const locale = useLocale();
    const [
        mode,
        setMode,
    ] = useState<FolderEditorMode>(
        null
    );

    const [
        item,
        setItem,
    ] = useState<
        LibraryFolderTreeNode | null
    >(null);

    const [
        name,
        setName,
    ] = useState("");

    const [
        destinationId,
        setDestinationId,
    ] = useState<
        number | null
    >(null);

    const [
        saving,
        setSaving,
    ] = useState(false);


    const destinationLabel =
        useMemo(
            () => {
                if (
                    destinationId === null
                ) {
                    return t("Bibliotecas");
                }

                return [
                    t("Bibliotecas"),
                    ...(
                        encontrarCaminhoPasta(
                            libraryTree,
                            destinationId
                        ) || []
                    ),
                ].join(" / ");
            },
            // Os textos saem no idioma atual.
            // eslint-disable-next-line react-hooks/exhaustive-deps
            [libraryTree, destinationId, locale]
        );


    const close = () => {
        setMode(null);
        setItem(null);
        setName("");
        setDestinationId(null);
        setSaving(false);
    };


    const openCreate = (
        parentId: number | null
    ) => {
        setLibraryError("");
        setLibrarySuccess("");

        closeFolderMenu();

        setMode("create");
        setItem(null);
        setName("");
        setDestinationId(
            parentId
        );
    };


    const openRename = (
        folder:
            LibraryFolderTreeNode
    ) => {
        setLibraryError("");
        setLibrarySuccess("");

        closeFolderMenu();

        setMode("rename");
        setItem(folder);
        setName(folder.name);
        setDestinationId(
            folder.parent_id
        );
    };


    const save = async () => {
        const normalizedName =
            name.trim();

        if (!mode) {
            return;
        }

        if (!normalizedName) {
            setLibraryError(
                t("Informe um nome para a pasta.")
            );

            return;
        }

        if (
            mode === "rename" &&
            !item
        ) {
            setLibraryError(
                t("Não foi possível identificar a pasta selecionada.")
            );

            return;
        }

        try {
            setSaving(true);

            setLibraryError("");
            setLibrarySuccess("");

            if (mode === "create") {
                await createLibraryFolder({
                    name:
                        normalizedName,

                    parent_id:
                        destinationId,
                });

                if (
                    destinationId !== null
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
                                destinationId
                            );

                            return next;
                        }
                    );
                }

                setLibrarySuccess(
                    t("Pasta criada com sucesso.")
                );

            } else {
                await updateLibraryFolder(
                    item!.id,
                    {
                        name:
                            normalizedName,
                    }
                );

                setLibrarySuccess(
                    t("Pasta renomeada com sucesso.")
                );
            }

            close();

            await carregarBibliotecas();

        } catch (error) {
            console.error(
                "Erro ao salvar pasta de Bibliotecas:",
                error
            );

            setLibraryError(
                obterMensagemErro(
                    error,
                    t("Não foi possível salvar a pasta.")
                )
            );

        } finally {
            setSaving(false);
        }
    };


    return {
        mode,
        name,
        destinationId,
        destinationLabel,
        saving,

        setName,
        setDestinationId,

        openCreate,
        openRename,
        close,
        save,
    };
}


export default useLibraryFolderEditor;
