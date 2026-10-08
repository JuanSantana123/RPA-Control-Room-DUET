// ============================================================
// SAVANNAZ CORE - ROBOT STUDIO - CHECKOUT
// ============================================================
//
// Responsabilidade:
// - consultar o Checkout oficial do projeto;
// - realizar Checkout;
// - realizar Checkin;
// - realizar Force Release;
// - determinar se o workspace pode ser editado;
// - manter o OUTPUT compartilhado usado pelas operações.
//
// O OUTPUT permanece aqui nesta etapa porque as operações de
// Checkout escrevem nele e o Workspace precisa chamar
// carregarCheckout() ao receber HTTP 423.
//
// Isso evita dependência circular entre os hooks sem alterar
// nenhuma regra funcional existente.
//
// NÃO controla:
// - árvore do workspace;
// - Monaco;
// - Libraries;
// - metadados do AutomationProject.
// ============================================================

import {
    useCallback,
    useEffect,
    useState,
} from "react";

import api from "../../services/api";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { useInteraction } from "../../context/useInteraction";

import type {
    ProjectCheckoutState,
} from "../../types/robotStudio";


interface UseRobotStudioCheckoutParams {
    projectId?: string;

    permissionsLoaded: boolean;
    canViewDevelopment: boolean;
    canEditWorkspace: boolean;
    canCheckout: boolean;
    canForceCheckoutRelease: boolean;

    // Recebemos somente a quantidade.
    // O Checkout precisa saber se existem alterações para
    // impedir Checkin, mas não precisa conhecer o Workspace.
    dirtyFilesCount: number;
}


// ============================================================
// HELPER - MENSAGEM DE ERRO
// ============================================================
//
// Mesma interpretação utilizada atualmente no RobotStudio.
// ============================================================

export function useRobotStudioCheckout({
    projectId,
    permissionsLoaded,
    canViewDevelopment,
    canEditWorkspace,
    canCheckout,
    canForceCheckoutRelease,
    dirtyFilesCount,
}: UseRobotStudioCheckoutParams) {

    const { confirm } = useInteraction();

    // ========================================================
    // OUTPUT
    // ========================================================

    const [
        showOutput,
        setShowOutput,
    ] = useState(true);


    const [
        outputLines,
        setOutputLines,
    ] = useState<string[]>([
        "[SAVANNAZ] Studio inicializado.",
        "[SAVANNAZ] Workspace pronto para desenvolvimento.",
    ]);


    // ========================================================
    // ESTADO DO CHECKOUT
    // ========================================================

    const [
        checkoutState,
        setCheckoutState,
    ] =
        useState<ProjectCheckoutState>({
            checked_out: false,
            owns_checkout: false,
            checkout: null,
        });


    const [
        loadingCheckout,
        setLoadingCheckout,
    ] = useState(true);


    const [
        checkoutActionLoading,
        setCheckoutActionLoading,
    ] = useState(false);


    // ========================================================
    // ESTADOS DERIVADOS
    // ========================================================

    const ownsCheckout =
        checkoutState.owns_checkout;


    // Continua exigindo exatamente:
    //
    // 1. Development:edit
    // 2. Checkout pertencente ao usuário atual.
    const canWriteWorkspace =
        canEditWorkspace &&
        ownsCheckout;


    const workspaceReadOnlyMessage =
        !canEditWorkspace
            ? (
                "Seu usuário não possui permissão Development:edit."
            )
            : checkoutState.checked_out
                ? (
                    `Projeto em Checkout por ${
                        checkoutState.checkout
                            ?.user_name ||
                        "outro usuário"
                    }.`
                )
                : canCheckout
                    ? (
                        "Realize Checkout para editar este projeto."
                    )
                    : (
                        "Seu usuário não possui permissão Development:checkout."
                    );


    // ========================================================
    // CARREGAR CHECKOUT
    // ========================================================

    const carregarCheckout = useCallback(
        async (
            registrarOutput = false,
            mostrarLoading = true
        ) => {

            if (
                !projectId ||
                !permissionsLoaded ||
                !canViewDevelopment
            ) {
                return;
            }


            try {

                if (mostrarLoading) {
                    setLoadingCheckout(
                        true
                    );
                }


                const response =
                    await api.get(
                        `/development/projects/${projectId}/checkout`
                    );


                const novoEstado:
                    ProjectCheckoutState = {

                    checked_out:
                        Boolean(
                            response.data
                                ?.checked_out
                        ),

                    owns_checkout:
                        Boolean(
                            response.data
                                ?.owns_checkout
                        ),

                    checkout:
                        response.data
                            ?.checkout ?? null,
                };


                setCheckoutState(
                    novoEstado
                );


                if (registrarOutput) {

                    if (
                        novoEstado
                            .owns_checkout
                    ) {

                        setOutputLines(
                            (current) => [
                                ...current,
                                "[SAVANNAZ] Você possui o Checkout deste projeto.",
                            ]
                        );

                    } else if (
                        novoEstado
                            .checked_out
                    ) {

                        setOutputLines(
                            (current) => [
                                ...current,

                                `[SAVANNAZ] Projeto em Checkout por ${
                                    novoEstado.checkout
                                        ?.user_name ||
                                    "outro usuário"
                                }.`,
                            ]
                        );

                    } else {

                        setOutputLines(
                            (current) => [
                                ...current,

                                "[SAVANNAZ] Projeto aberto em modo somente leitura.",
                            ]
                        );
                    }
                }

            } catch (err: unknown) {

                console.error(
                    "Erro ao consultar Checkout:",
                    err
                );


                setCheckoutState({
                    checked_out: false,
                    owns_checkout: false,
                    checkout: null,
                });


                const mensagem =
                    getApiErrorMessage(
                        err,
                        "Não foi possível consultar o Checkout."
                    );


                setOutputLines(
                    (current) => [
                        ...current,
                        `[SAVANNAZ] ERRO: ${mensagem}`,
                    ]
                );

            } finally {

                if (mostrarLoading) {
                    setLoadingCheckout(
                        false
                    );
                }
            }
        },
        [canViewDevelopment, permissionsLoaded, projectId]
    );


    // ========================================================
    // CONSULTA INICIAL
    // ========================================================

    useEffect(() => {

        if (
            !permissionsLoaded ||
            !canViewDevelopment
        ) {
            return;
        }


        const initialLoad = window.setTimeout(
            () => void carregarCheckout(true),
            0
        );

        return () => window.clearTimeout(initialLoad);

    }, [
        projectId,
        permissionsLoaded,
        canViewDevelopment,
        carregarCheckout,
    ]);


    // ========================================================
    // SINCRONIZAÇÃO DO LOCK
    // ========================================================
    //
    // Outro usuário ou um administrador pode alterar o Checkout
    // enquanto este Studio permanece aberto. Atualizamos o estado
    // silenciosamente para que o modo leitura/escrita acompanhe o
    // lock oficial sem exigir refresh da página.
    // ========================================================

    useEffect(() => {

        if (
            !projectId ||
            !permissionsLoaded ||
            !canViewDevelopment
        ) {
            return;
        }

        const intervalId = window.setInterval(
            () => void carregarCheckout(
                false,
                false
            ),
            5000
        );

        return () => window.clearInterval(
            intervalId
        );

    }, [
        projectId,
        permissionsLoaded,
        canViewDevelopment,
        carregarCheckout,
    ]);


    // ========================================================
    // REALIZAR CHECKOUT
    // ========================================================

    const realizarCheckout =
        async () => {

            if (
                !projectId ||
                !canCheckout ||
                checkoutActionLoading
            ) {
                return;
            }


            try {

                setCheckoutActionLoading(
                    true
                );


                await api.post(
                    `/development/projects/${projectId}/checkout`
                );


                await carregarCheckout(
                    false
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        "[SAVANNAZ] Checkout realizado. Workspace liberado para edição.",
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao realizar Checkout:",
                    err
                );


                // Outro usuário pode ter adquirido o Checkout
                // antes desta requisição.
                await carregarCheckout(
                    false
                );


                const mensagem =
                    getApiErrorMessage(
                        err,
                        "Não foi possível realizar o Checkout."
                    );


                setOutputLines(
                    (current) => [
                        ...current,
                        `[SAVANNAZ] CHECKOUT: ${mensagem}`,
                    ]
                );

            } finally {

                setCheckoutActionLoading(
                    false
                );
            }
        };


    // ========================================================
    // REALIZAR CHECKIN
    // ========================================================

    const realizarCheckin =
        async () => {

            if (
                !projectId ||
                !canCheckout ||
                !ownsCheckout ||
                checkoutActionLoading
            ) {
                return;
            }


            // Mantém exatamente o bloqueio existente:
            // nenhum Checkin com arquivo não salvo.
            if (
                dirtyFilesCount > 0
            ) {

                setOutputLines(
                    (current) => [
                        ...current,

                        "[SAVANNAZ] CHECKIN BLOQUEADO: salve as alterações antes de liberar o projeto.",
                    ]
                );

                return;
            }


            try {

                setCheckoutActionLoading(
                    true
                );


                await api.post(
                    `/development/projects/${projectId}/checkin`
                );


                await carregarCheckout(
                    false
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        "[SAVANNAZ] Checkin realizado. Projeto voltou para modo somente leitura.",
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao realizar Checkin:",
                    err
                );


                await carregarCheckout(
                    false
                );


                const mensagem =
                    getApiErrorMessage(
                        err,
                        "Não foi possível realizar o Checkin."
                    );


                setOutputLines(
                    (current) => [
                        ...current,
                        `[SAVANNAZ] CHECKIN: ${mensagem}`,
                    ]
                );

            } finally {

                setCheckoutActionLoading(
                    false
                );
            }
        };


    // ========================================================
    // FORCE RELEASE
    // ========================================================

    const realizarForceReleaseCheckout =
        async () => {

            if (
                !projectId ||
                !canForceCheckoutRelease ||
                !checkoutState.checked_out ||
                ownsCheckout ||
                checkoutActionLoading
            ) {
                return;
            }


            const checkoutOwner =
                checkoutState.checkout
                    ?.user_name ||
                "outro usuário";


            const confirmed = await confirm({
                title: "Forçar liberação do checkout?",
                description: `${checkoutOwner} perderá o bloqueio de edição deste projeto.`,
                detail: "Alterações ainda não salvas pelo usuário podem ser perdidas.",
                confirmLabel: "Forçar liberação",
                tone: "danger",
            });


            if (!confirmed) {
                return;
            }


            try {

                setCheckoutActionLoading(
                    true
                );


                await api.post(
                    `/development/projects/${projectId}/checkout/force-release`
                );


                await carregarCheckout(
                    false
                );


                setOutputLines(
                    (current) => [
                        ...current,

                        `[SAVANNAZ] Force Release realizado. Checkout de ${checkoutOwner} liberado.`,
                    ]
                );

            } catch (err: unknown) {

                console.error(
                    "Erro ao realizar Force Release:",
                    err
                );


                await carregarCheckout(
                    false
                );


                const mensagem =
                    getApiErrorMessage(
                        err,
                        "Não foi possível forçar a liberação do Checkout."
                    );


                setOutputLines(
                    (current) => [
                        ...current,

                        `[SAVANNAZ] FORCE RELEASE: ${mensagem}`,
                    ]
                );

            } finally {

                setCheckoutActionLoading(
                    false
                );
            }
        };


    return {
        // Checkout.
        checkoutState,
        loadingCheckout,
        checkoutActionLoading,

        ownsCheckout,
        canWriteWorkspace,
        workspaceReadOnlyMessage,

        carregarCheckout,
        realizarCheckout,
        realizarCheckin,
        realizarForceReleaseCheckout,

        // OUTPUT compartilhado.
        showOutput,
        setShowOutput,
        outputLines,
        setOutputLines,
    };
}
