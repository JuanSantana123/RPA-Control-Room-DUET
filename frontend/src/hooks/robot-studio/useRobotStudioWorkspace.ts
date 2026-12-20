// ============================================================
// SAVANNAZ CORE - ROBOT STUDIO - WORKSPACE
// ============================================================
//
// Responsabilidade:
// - carregar a árvore real do AutomationProject;
// - abrir arquivos sob demanda;
// - controlar abas abertas;
// - controlar arquivo ativo;
// - controlar arquivos modificados;
// - editar e salvar arquivos;
// - criar arquivos e pastas;
// - renomear arquivos e pastas;
// - excluir arquivos e pastas;
// - controlar seleção e expansão do Explorer.
//
// Integrações:
// - API oficial do Development Workspace;
// - Checkout, para sincronizar perda de bloqueio HTTP 423;
// - Output do Studio, para manter as mensagens já existentes.
//
// IMPORTANTE:
// Este hook NÃO altera regras funcionais do RobotStudio.
// Ele apenas move para uma unidade própria a lógica que antes
// permanecia diretamente dentro da página RobotStudio.tsx.
//
// NÃO controla:
// - permissões;
// - aquisição/liberação de Checkout;
// - catálogo de Libraries;
// - componentes visuais.
// ============================================================

import {
    useCallback,
    useEffect,
    useMemo,
    useState,
} from "react";

import api from "../../services/api";
import {
    getApiErrorMessage,
    getApiErrorStatus,
} from "../../utils/apiErrors";

import type {
    OpenTab,
    StudioNode,
} from "../../types/robotStudio";

import {
    addNodeToFolder,
    findNodeById,
    pathBelongsToNode,
    remapWorkspacePath,
    removeNodeById,
    renameNodePath,
    updateFileContent,
} from "../../utils/robotStudioTree";
import { useInteraction } from "../../context/useInteraction";
import { intlLocale, t } from "../../i18n/index.ts";


// ============================================================
// CONTRATO DO HOOK
// ============================================================

// ============================================================
// ARQUIVOS NÃO EDITÁVEIS NO MONACO
// ============================================================
//
// O Studio continua exibindo estes arquivos no Explorer, porém
// não tenta carregá-los como UTF-8. Eles podem ser baixados ou
// manipulados pela IDE externa.
// ============================================================

const NON_EDITABLE_BINARY_EXTENSIONS = new Set([
    ".dll",
    ".exe",
    ".pyd",
    ".so",
    ".dylib",
    ".bin",
    ".zip",
    ".rar",
    ".7z",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".xlsx",
    ".xls",
    ".docx",
    ".doc",
]);

const isNonEditableBinaryFile = (
    filename: string
): boolean => {
    const normalized =
        filename.toLowerCase();

    return Array.from(
        NON_EDITABLE_BINARY_EXTENSIONS
    ).some(
        (extension) =>
            normalized.endsWith(
                extension
            )
    );
};


interface UseRobotStudioWorkspaceParams {

    projectId?: string;

    permissionsLoaded: boolean;

    canViewDevelopment: boolean;

    canWriteWorkspace: boolean;

    // Função oficial do hook de Checkout.
    // É utilizada quando o backend informa HTTP 423.
    carregarCheckout: (
        registrarOutput?: boolean
    ) => Promise<void>;

    // Output continua compartilhado com as demais operações
    // do Studio para preservar a sequência atual das mensagens.
    setOutputLines: React.Dispatch<
        React.SetStateAction<string[]>
    >;
}


// ============================================================
// HELPER - ERRO DA API
// ============================================================
//
// Mantém a mesma leitura de detail/message já utilizada
// atualmente pelo RobotStudio.
// ============================================================

// ============================================================
// HOOK
// ============================================================

export function useRobotStudioWorkspace({
    projectId,
    permissionsLoaded,
    canViewDevelopment,
    canWriteWorkspace,
    carregarCheckout,
    setOutputLines,
}: UseRobotStudioWorkspaceParams) {

    const { confirm } = useInteraction();

    // ========================================================
    // ÁRVORE DO WORKSPACE
    // ========================================================

    const [
        workspace,
        setWorkspace,
    ] = useState<StudioNode[]>([]);


    // ========================================================
    // ARQUIVO ATIVO
    // ========================================================

    const [
        activeFileId,
        setActiveFileId,
    ] = useState("");


    // ========================================================
    // ABAS ABERTAS
    // ========================================================

    const [
        openTabs,
        setOpenTabs,
    ] = useState<OpenTab[]>([]);


    // ========================================================
    // PASTAS EXPANDIDAS
    // ========================================================

    const [
        expandedFolders,
        setExpandedFolders,
    ] = useState<Set<string>>(
        new Set(["elements"])
    );


    // ========================================================
    // PASTA SELECIONADA
    // ========================================================

    const [
        selectedFolderId,
        setSelectedFolderId,
    ] =
        useState<string | null>(
            null
        );


    // ========================================================
    // ARQUIVOS MODIFICADOS
    // ========================================================

    const [
        dirtyFiles,
        setDirtyFiles,
    ] =
        useState<Set<string>>(
            new Set()
        );


    const dirty =
        dirtyFiles.size > 0;


    // ========================================================
    // ARQUIVO ATIVO COMPLETO
    // ========================================================

    const activeFile =
        useMemo(
            () => (
                activeFileId
                    ? findNodeById(
                        workspace,
                        activeFileId
                    )
                    : null
            ),
            [
                workspace,
                activeFileId,
            ]
        );


    // ========================================================
    // CARREGAR WORKSPACE REAL
    // ========================================================
    //
    // 1. consulta a árvore real do projeto;
    // 2. não baixa o conteúdo de todos os arquivos;
    // 3. limpa os estados pertencentes ao projeto anterior;
    // 4. deixa a abertura do arquivo inicial para o domínio de EntryPoint.
    // ========================================================

    useEffect(() => {

        const carregarWorkspace =
            async () => {

                if (
                    !projectId ||
                    !permissionsLoaded ||
                    !canViewDevelopment
                ) {
                    return;
                }


                try {

                    // --------------------------------------------
                    // ÁRVORE
                    // --------------------------------------------

                    const treeResponse =
                        await api.get(
                            `/development/projects/${projectId}/workspace/tree`
                        );


                    const tree:
                        StudioNode[] =
                            treeResponse.data?.tree || [];


                    setWorkspace(
                        tree
                    );


                    // Limpa estados pertencentes ao projeto anterior.
                    setActiveFileId("");

                    setOpenTabs([]);

                    setSelectedFolderId(
                        null
                    );

                    setDirtyFiles(
                        new Set()
                    );


                    // Mantém elements aberta inicialmente.
                    setExpandedFolders(
                        new Set(["elements"])
                    );


                    // --------------------------------------------
                    // --------------------------------------------
                    // WORKSPACE PRONTO
                    // --------------------------------------------
                    //
                    // O Workspace carrega apenas a árvore e seus estados.
                    // A seleção/abertura do arquivo inicial pertence ao
                    // useRobotStudioEntrypoint, que respeita entrypoint_path.
                    //
                    // main.py continua sendo apenas o padrão legado do
                    // AutomationProject, não um arquivo especial do Studio.
                    // --------------------------------------------

                    setOutputLines(
                        (current) => [
                            ...current,

                            t("[SAVANNAZ] Workspace carregado do Control Room."),
                        ]
                    );

                } catch (err: unknown) {

                    console.error(
                        "Erro ao carregar workspace:",
                        err
                    );


                    const mensagem = getApiErrorMessage(
                        err,
                        t("Não foi possível carregar o workspace.")
                    );


                    setOutputLines(
                        (current) => [
                            ...current,

                            t("[SAVANNAZ] ERRO: {mensagem}", { mensagem }),
                        ]
                    );
                }
            };


        carregarWorkspace();

    }, [
        projectId,
        permissionsLoaded,
        canViewDevelopment,
        setOutputLines,
    ]);


    // ========================================================
    // ABRIR ARQUIVO
    // ========================================================

    const openFile =
        async (
            node: StudioNode
        ) => {

            if (
                node.type !== "file" ||
                !projectId ||
                !canViewDevelopment
            ) {
                return;
            }


            // Arquivos binários/empacotados aparecem no Explorer,
            // mas não são enviados ao endpoint textual do Monaco.
            if (
                isNonEditableBinaryFile(
                    node.name
                )
            ) {
                setOutputLines(
                    (current) => [
                        ...current,
                        t("[SAVANNAZ] {name} é um arquivo não textual. Use Download ou abra o projeto na IDE externa.", { name: node.name }),
                    ]
                );

                return;
            }


            // Seleciona imediatamente a aba.
            setActiveFileId(
                node.id
            );


            // Abre a aba somente se ainda não existir.
            setOpenTabs(
                (current) => {

                    if (
                        current.some(
                            (tab) =>
                                tab.id ===
                                node.id
                        )
                    ) {
                        return current;
                    }


                    return [
                        ...current,

                        {
                            id:
                                node.id,

                            name:
                                node.name,
                        },
                    ];
                }
            );


            // `undefined` significa que o conteúdo ainda não
            // foi buscado. String vazia significa arquivo já
            // carregado e realmente vazio.
            if (
                node.content !== undefined
            ) {
                return;
            }


            try {

                const response =
                    await api.get(
                        `/development/projects/${projectId}/workspace/file`,
                        {
                            params: {
                                path:
                                    node.id,
                            },
                        }
                    );


                const content =
                    response.data?.content ??
                    "";


                setWorkspace(
                    (current) =>
                        updateFileContent(
                            current,
                            node.id,
                            content
                        )
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao abrir arquivo do workspace:",
                    err
                );


                const mensagem = getApiErrorMessage(
                        err,
                        t("Não foi possível abrir o arquivo.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO: {mensagem}", { mensagem }),
                    ]
                );
            }
        };


    // ========================================================
    // FECHAR ABA
    // ========================================================

    const closeTab =
        (
            tabId: string
        ) => {

            setOpenTabs(
                (current) => {

                    const currentIndex =
                        current.findIndex(
                            (tab) =>
                                tab.id ===
                                tabId
                        );


                    const filtered =
                        current.filter(
                            (tab) =>
                                tab.id !==
                                tabId
                        );


                    if (
                        activeFileId ===
                        tabId
                    ) {

                        const fallback =
                            filtered[
                                Math.max(
                                    0,
                                    currentIndex - 1
                                )
                            ] ||
                            filtered[0];


                        setActiveFileId(
                            fallback?.id || ""
                        );
                    }


                    return filtered;
                }
            );
        };


    // ========================================================
    // ALTERAÇÃO NO MONACO
    // ========================================================

    const handleEditorChange =
        (
            value?: string
        ) => {

            if (
                !canWriteWorkspace ||
                !projectId ||
                !activeFile ||
                activeFile.type !== "file"
            ) {
                return;
            }


            setWorkspace(
                (current) =>
                    updateFileContent(
                        current,
                        activeFile.id,
                        value || ""
                    )
            );


            setDirtyFiles(
                (current) => {

                    const next =
                        new Set(current);


                    next.add(
                        activeFile.id
                    );


                    return next;
                }
            );
        };


    // ========================================================
    // SALVAR ARQUIVO
    // ========================================================
    //
    // Somente o arquivo ativo é enviado.
    //
    // PUT
    // /development/projects/{project_id}/workspace/file
    // ========================================================

    const saveWorkspace = useCallback(
        async () => {

            if (
                !canWriteWorkspace ||
                !projectId ||
                !activeFile ||
                activeFile.type !== "file"
            ) {
                return;
            }


            try {

                await api.put(
                    `/development/projects/${projectId}/workspace/file`,
                    {
                        path:
                            activeFile.id,

                        content:
                            activeFile.content ??
                            "",
                    }
                );


                setDirtyFiles(
                    (current) => {

                        const next =
                            new Set(current);


                        next.delete(
                            activeFile.id
                        );


                        return next;
                    }
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] {name} salvo às {hora}.", { name: activeFile.name, hora: new Date().toLocaleTimeString(intlLocale()) }),
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao salvar arquivo:",
                    err
                );


                if (
                    getApiErrorStatus(err) ===
                    423
                ) {

                    await carregarCheckout(
                        false
                    );
                }


                const mensagem =
                    getApiErrorMessage(
                        err,
                        t("Não foi possível salvar o arquivo.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO AO SALVAR: {mensagem}", { mensagem }),
                    ]
                );
            }
        },
        [
            activeFile,
            canWriteWorkspace,
            carregarCheckout,
            projectId,
            setOutputLines,
        ]
    );


    // ========================================================
    // CTRL+S / CMD+S
    // ========================================================

    useEffect(() => {

        const handleKeyDown =
            (
                event: KeyboardEvent
            ) => {

                if (
                    (
                        event.ctrlKey ||
                        event.metaKey
                    ) &&
                    event.key
                        .toLowerCase() ===
                        "s"
                ) {

                    event.preventDefault();

                    saveWorkspace();
                }
            };


        window.addEventListener(
            "keydown",
            handleKeyDown
        );


        return () => {

            window.removeEventListener(
                "keydown",
                handleKeyDown
            );
        };

    }, [
        saveWorkspace,
    ]);


    // ========================================================
    // CRIAR ARQUIVO EM UMA PASTA
    // ========================================================

    const createFileInFolder =
        async (
            targetFolderId:
                string | null
        ) => {

            // O contêiner técnico das Libraries não pode receber
            // arquivos diretamente.
            if (
                targetFolderId ===
                "_libraries"
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Selecione uma biblioteca para criar arquivos dentro dela."),
                    ]
                );

                return;
            }


            const name =
                window
                    .prompt(
                        t("Nome do novo arquivo:")
                    )
                    ?.trim();


            if (
                !canWriteWorkspace ||
                !name ||
                !projectId
            ) {
                return;
            }


            const path =
                targetFolderId
                    ? `${targetFolderId}/${name}`
                    : name;


            try {

                await api.post(
                    `/development/projects/${projectId}/workspace/files`,
                    {
                        path,
                    }
                );


                const newNode:
                    StudioNode = {

                    id:
                        path,

                    name,

                    type:
                        "file",

                    content:
                        "",
                };


                setWorkspace(
                    (current) =>
                        addNodeToFolder(
                            current,
                            targetFolderId,
                            newNode
                        )
                );


                if (targetFolderId) {

                    setExpandedFolders(
                        (current) => {

                            const next =
                                new Set(
                                    current
                                );


                            next.add(
                                targetFolderId
                            );


                            return next;
                        }
                    );
                }


                await openFile(
                    newNode
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Arquivo criado: {path}", { path }),
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao criar arquivo:",
                    err
                );


                if (
                    getApiErrorStatus(err) ===
                    423
                ) {

                    await carregarCheckout(
                        false
                    );
                }


                const mensagem =
                    getApiErrorMessage(
                        err,
                        t("Não foi possível criar o arquivo.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO: {mensagem}", { mensagem }),
                    ]
                );
            }
        };


    // ========================================================
    // CRIAR PASTA DENTRO DE OUTRA PASTA
    // ========================================================

    const createFolderInFolder =
        async (
            targetFolderId:
                string | null
        ) => {

            if (
                targetFolderId ===
                "_libraries"
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Use o botão 'Lib' para criar ou adicionar uma biblioteca."),
                    ]
                );

                return;
            }


            const name =
                window
                    .prompt(
                        t("Nome da nova pasta:")
                    )
                    ?.trim();


            if (
                !canWriteWorkspace ||
                !name ||
                !projectId
            ) {
                return;
            }


            const path =
                targetFolderId
                    ? `${targetFolderId}/${name}`
                    : name;


            try {

                await api.post(
                    `/development/projects/${projectId}/workspace/folders`,
                    {
                        path,
                    }
                );


                const newNode:
                    StudioNode = {

                    id:
                        path,

                    name,

                    type:
                        "folder",

                    children:
                        [],
                };


                setWorkspace(
                    (current) =>
                        addNodeToFolder(
                            current,
                            targetFolderId,
                            newNode
                        )
                );


                setExpandedFolders(
                    (current) => {

                        const next =
                            new Set(
                                current
                            );


                        next.add(
                            newNode.id
                        );


                        if (
                            targetFolderId
                        ) {

                            next.add(
                                targetFolderId
                            );
                        }


                        return next;
                    }
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Pasta criada: {path}", { path }),
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao criar pasta:",
                    err
                );


                if (
                    getApiErrorStatus(err) ===
                    423
                ) {

                    await carregarCheckout(
                        false
                    );
                }


                const mensagem =
                    getApiErrorMessage(
                        err,
                        t("Não foi possível criar a pasta.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO: {mensagem}", { mensagem }),
                    ]
                );
            }
        };


    // ========================================================
    // BOTÕES GLOBAIS DO EXPLORER
    // ========================================================

    const createFile =
        async () => {

            await createFileInFolder(
                selectedFolderId
            );
        };


    const createFolder =
        async () => {

            await createFolderInFolder(
                selectedFolderId
            );
        };


    // ========================================================
    // RENOMEAR ITEM
    // ========================================================

    const renomearItem =
        async (
            node: StudioNode
        ) => {

            if (
                !canWriteWorkspace ||
                !projectId
            ) {
                return;
            }


            // main.py continua protegido.
            if (
                node.id === "main.py"
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] main.py não pode ser renomeado."),
                    ]
                );

                return;
            }


            // Protege SOMENTE:
            //
            // _libraries/<namespace>/__init__.py
            //
            // __init__.py de subpastas continua editável.
            const isLibraryRootInit =
                /^_libraries\/[^/]+\/__init__\.py$/.test(
                    node.id
                );


            if (
                isLibraryRootInit
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] __init__.py da raiz de uma Biblioteca não pode ser renomeado."),
                    ]
                );

                return;
            }


            const novoNome =
                window
                    .prompt(
                        t("Novo nome para \"{name}\":", { name: node.name }),
                        node.name
                    )
                    ?.trim();


            if (!novoNome) {
                return;
            }


            if (
                novoNome ===
                node.name
            ) {
                return;
            }


            try {

                const response =
                    await api.patch(
                        `/development/projects/${projectId}/workspace/item`,
                        {
                            path:
                                node.id,

                            new_name:
                                novoNome,
                        }
                    );


                const newPath:
                    string | undefined =
                        response.data
                            ?.new_path;


                if (!newPath) {

                    throw new Error(
                        t("O backend não retornou o novo caminho do item.")
                    );
                }


                const oldPath =
                    node.id;


                // --------------------------------------------
                // ÁRVORE
                // --------------------------------------------

                setWorkspace(
                    (current) =>
                        renameNodePath(
                            current,
                            oldPath,
                            newPath,
                            novoNome
                        )
                );


                // --------------------------------------------
                // ABAS
                // --------------------------------------------

                setOpenTabs(
                    (current) =>
                        current.map(
                            (tab) => {

                                const nextId =
                                    remapWorkspacePath(
                                        tab.id,
                                        oldPath,
                                        newPath
                                    );


                                return {
                                    ...tab,

                                    id:
                                        nextId,

                                    name:
                                        tab.id ===
                                        oldPath
                                            ? novoNome
                                            : tab.name,
                                };
                            }
                        )
                );


                // --------------------------------------------
                // ARQUIVO ATIVO
                // --------------------------------------------

                setActiveFileId(
                    (current) =>
                        remapWorkspacePath(
                            current,
                            oldPath,
                            newPath
                        )
                );


                // --------------------------------------------
                // DIRTY FILES
                // --------------------------------------------

                setDirtyFiles(
                    (current) => {

                        const next =
                            new Set<string>();


                        current.forEach(
                            (path) => {

                                next.add(
                                    remapWorkspacePath(
                                        path,
                                        oldPath,
                                        newPath
                                    )
                                );
                            }
                        );


                        return next;
                    }
                );


                // --------------------------------------------
                // PASTA SELECIONADA
                // --------------------------------------------

                setSelectedFolderId(
                    (current) =>
                        current
                            ? remapWorkspacePath(
                                current,
                                oldPath,
                                newPath
                            )
                            : null
                );


                // --------------------------------------------
                // PASTAS EXPANDIDAS
                // --------------------------------------------

                setExpandedFolders(
                    (current) => {

                        const next =
                            new Set<string>();


                        current.forEach(
                            (path) => {

                                next.add(
                                    remapWorkspacePath(
                                        path,
                                        oldPath,
                                        newPath
                                    )
                                );
                            }
                        );


                        return next;
                    }
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Renomeado: {oldPath} → {newPath}", { oldPath, newPath }),
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao renomear item:",
                    err
                );


                if (
                    getApiErrorStatus(err) ===
                    423
                ) {

                    await carregarCheckout(
                        false
                    );
                }


                const mensagem =
                    getApiErrorMessage(
                        err,
                        t("Não foi possível renomear o item.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO AO RENOMEAR: {mensagem}", { mensagem }),
                    ]
                );
            }
        };


    // ========================================================
    // EXCLUIR ITEM
    // ========================================================

    const excluirItem =
        async (
            node: StudioNode
        ) => {

            if (
                !canWriteWorkspace ||
                !projectId
            ) {
                return;
            }


            if (
                node.id === "main.py"
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] main.py não pode ser excluído."),
                    ]
                );

                return;
            }


            const possuiAlteracaoNaoSalva =
                Array
                    .from(
                        dirtyFiles
                    )
                    .some(
                        (path) =>
                            pathBelongsToNode(
                                path,
                                node.id
                            )
                    );


            const confirmado = await confirm({
                title:
                    node.type === "folder"
                        ? t("Excluir a pasta “{name}”?", { name: node.name })
                        : t("Excluir o arquivo “{name}”?", { name: node.name }),
                description:
                    node.type === "folder"
                        ? t("Todo o conteúdo da pasta também será excluído do projeto.")
                        : t("O arquivo será removido do workspace do projeto."),
                detail: possuiAlteracaoNaoSalva
                    ? t("Existem alterações não salvas neste item e elas serão perdidas.")
                    : t("Esta ação não pode ser desfeita."),
                confirmLabel:
                    node.type === "folder"
                        ? t("Excluir pasta")
                        : t("Excluir arquivo"),
                tone: "danger",
            });


            if (!confirmado) {
                return;
            }


            try {

                await api.delete(
                    `/development/projects/${projectId}/workspace/item`,
                    {
                        params: {
                            path:
                                node.id,

                            recursive:
                                node.type ===
                                "folder",
                        },
                    }
                );


                const deletedPath =
                    node.id;


                // --------------------------------------------
                // EXPLORER
                // --------------------------------------------

                setWorkspace(
                    (current) =>
                        removeNodeById(
                            current,
                            deletedPath
                        )
                );


                // --------------------------------------------
                // ABAS
                // --------------------------------------------

                setOpenTabs(
                    (current) =>
                        current.filter(
                            (tab) =>
                                !pathBelongsToNode(
                                    tab.id,
                                    deletedPath
                                )
                        )
                );


                // --------------------------------------------
                // ARQUIVO ATIVO
                // --------------------------------------------

                setActiveFileId(
                    (current) => {

                        if (
                            pathBelongsToNode(
                                current,
                                deletedPath
                            )
                        ) {
                            return "";
                        }


                        return current;
                    }
                );


                // --------------------------------------------
                // DIRTY FILES
                // --------------------------------------------

                setDirtyFiles(
                    (current) => {

                        const next =
                            new Set<string>();


                        current.forEach(
                            (path) => {

                                if (
                                    !pathBelongsToNode(
                                        path,
                                        deletedPath
                                    )
                                ) {

                                    next.add(
                                        path
                                    );
                                }
                            }
                        );


                        return next;
                    }
                );


                // --------------------------------------------
                // PASTA SELECIONADA
                // --------------------------------------------

                setSelectedFolderId(
                    (current) => {

                        if (
                            current &&
                            pathBelongsToNode(
                                current,
                                deletedPath
                            )
                        ) {
                            return null;
                        }


                        return current;
                    }
                );


                // --------------------------------------------
                // PASTAS EXPANDIDAS
                // --------------------------------------------

                setExpandedFolders(
                    (current) => {

                        const next =
                            new Set<string>();


                        current.forEach(
                            (path) => {

                                if (
                                    !pathBelongsToNode(
                                        path,
                                        deletedPath
                                    )
                                ) {

                                    next.add(
                                        path
                                    );
                                }
                            }
                        );


                        return next;
                    }
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] Excluído: {deletedPath}", { deletedPath }),
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao excluir item:",
                    err
                );


                if (
                    getApiErrorStatus(err) ===
                    423
                ) {

                    await carregarCheckout(
                        false
                    );
                }


                const mensagem =
                    getApiErrorMessage(
                        err,
                        t("Não foi possível excluir o item.")
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        t("[SAVANNAZ] ERRO AO EXCLUIR: {mensagem}", { mensagem }),
                    ]
                );
            }
        };


    // ========================================================
    // EXPANDIR / RECOLHER
    // ========================================================

    const toggleFolder =
        (
            folderId: string
        ) => {

            setExpandedFolders(
                (current) => {

                    const next =
                        new Set(
                            current
                        );


                    if (
                        next.has(
                            folderId
                        )
                    ) {

                        next.delete(
                            folderId
                        );

                    } else {

                        next.add(
                            folderId
                        );
                    }


                    return next;
                }
            );
        };


    return {
        // Árvore.
        workspace,
        setWorkspace,

        // Arquivo ativo.
        activeFileId,
        setActiveFileId,
        activeFile,

        // Abas.
        openTabs,
        setOpenTabs,

        // Explorer.
        expandedFolders,
        setExpandedFolders,

        selectedFolderId,
        setSelectedFolderId,

        // Alterações.
        dirtyFiles,
        setDirtyFiles,
        dirty,

        // Operações.
        openFile,
        closeTab,
        handleEditorChange,
        saveWorkspace,

        createFile,
        createFolder,

        createFileInFolder,
        createFolderInFolder,

        renomearItem,
        excluirItem,

        toggleFolder,
    };
}
