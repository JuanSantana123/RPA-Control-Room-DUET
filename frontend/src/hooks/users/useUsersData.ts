// ============================================================
// SAVANNAZ CORE - USERS - DATA HOOK
// ============================================================
//
// Hook principal de dados da gestão de usuários.
//
// Responsabilidade:
// - carregar permissões do usuário logado;
// - carregar usuários quando houver Users:view;
// - carregar Roles quando houver Roles:view;
// - criar usuários;
// - excluir usuários;
// - ativar/desativar usuários;
// - controlar mensagens globais.
//
// Integrações:
// - GET    /auth/me
// - GET    /auth/users
// - GET    /roles
// - POST   /auth/users
// - DELETE /auth/users/{user_id}
// - PATCH  /auth/users/{user_id}/status
//
// Este hook NÃO:
// - edita Roles de um usuário;
// - altera senha;
// - renderiza componentes.
//
// Essas responsabilidades ficam em hooks específicos.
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
import { useAuth } from "../../context/useAuth";

import type { InitialPasswordTarget } from "./useInitialPassword";
import type {
    InitialPasswordResult,
    SecondFactor,
    User,
    UserAvailableRole,
} from "../../types/users";
import { t } from "../../i18n/index.ts";


// ============================================================
// HOOK
// ============================================================

export function useUsersData() {

    const { confirm } = useInteraction();
    const { user, loading: authLoading, can } = useAuth();
    const permissions = user?.permissions ?? [];
    const permissionsLoaded = !authLoading;
    const canViewUsers = can("Users:view");
    const canCreateUsers = can("Users:create");
    const canEditUsers = can("Users:edit");
    const canDeleteUsers = can("Users:delete");
    const canViewRoles = can("Roles:view");

    // ========================================================
    // USUÁRIOS / PERMISSÕES
    // ========================================================

    const [
        users,
        setUsers,
    ] = useState<User[]>([]);


    const [
        loading,
        setLoading,
    ] = useState(canViewUsers);


    // ========================================================
    // MENSAGENS
    // ========================================================

    const [
        error,
        setError,
    ] = useState("");


    const [creating, setCreating] = useState(false);

    const [
        success,
        setSuccess,
    ] = useState("");


    // ========================================================
    // NOVO USUÁRIO
    // ========================================================

    const [
        username,
        setUsername,
    ] = useState("");


    const [
        name,
        setName,
    ] = useState("");


    // ========================================================
    // ROLES DISPONÍVEIS
    // ========================================================

    const [email, setEmail] = useState("");
    const [secondFactor, setSecondFactor] = useState<SecondFactor>("totp");

    const [
        roles,
        setRoles,
    ] = useState<UserAvailableRole[]>([]);


    const [
        selectedRoleId,
        setSelectedRoleId,
    ] = useState<number | "">("");


    // ========================================================
    // BUSCAR USUÁRIOS
    // ========================================================

    const carregarUsuarios =
        useCallback(
            async () => {

                try {

                    setLoading(true);
                    setError("");


                    const response =
                        await api.get(
                            "/auth/users"
                        );


                    setUsers(
                        response.data
                    );

                } catch (err) {

                    console.error(
                        "Erro ao carregar usuários:",
                        err
                    );


                    setError(
                        t("Não foi possível carregar os usuários.")
                    );

                } finally {

                    setLoading(false);
                }
            },
            []
        );


    // ========================================================
    // CARREGAR ROLES
    // ========================================================

    const carregarRoles =
        useCallback(
            async () => {

                try {

                    const response =
                        await api.get(
                            "/roles"
                        );


                    setRoles(
                        response.data
                    );

                } catch (err) {

                    console.error(
                        "Erro ao carregar Roles:",
                        err
                    );


                    setError(
                        t("Não foi possível carregar as Roles.")
                    );
                }
            },
            []
        );


    // ========================================================
    // CARREGAMENTO INICIAL
    // ========================================================
    //
    // O AuthProvider é a fonte única da sessão e das permissões.
    // Este hook reage somente às capacidades já carregadas.
    // ========================================================

    useEffect(() => {

        if (authLoading) {
            return;
        }

        const initialLoad = window.setTimeout(() => {
            const requests: Promise<void>[] = [];

            if (canViewUsers) {
                requests.push(carregarUsuarios());
            }

            if (canViewRoles) {
                requests.push(carregarRoles());
            }

            void Promise.all(requests);
        }, 0);

        return () => window.clearTimeout(initialLoad);

    }, [
        authLoading,
        canViewRoles,
        canViewUsers,
        carregarRoles,
        carregarUsuarios,
    ]);


    // ========================================================
    // CRIAR USUÁRIO
    // ========================================================

    const criarUsuario =
        async (
            onCreated: (user: InitialPasswordTarget, result: InitialPasswordResult | null) => void
        ) => {

            if (creating) return;

            if (!canCreateUsers) {
                setError(t("Você não possui permissão para criar usuários."));
                return;
            }

            setError("");
            setSuccess("");


            if (!username.trim()) {

                setError(
                    t("Informe o username.")
                );

                return;
            }


            if (!name.trim()) {

                setError(
                    t("Informe o nome.")
                );

                return;
            }


            if (secondFactor === "email" && !email.trim()) {
                setError(t("Informe o e-mail que vai receber o código."));
                return;
            }


            setCreating(true);

            try {

                const response =
                    await api.post(
                        "/auth/users",
                        {
                            username:
                                username.trim(),

                            name:
                                name.trim(),

                            role_id:
                                selectedRoleId === ""
                                    ? null
                                    : Number(
                                        selectedRoleId
                                    ),

                            email: email.trim() || null,
                            second_factor: secondFactor,
                        }
                    );


                if (
                    response.data?.status ===
                    "success"
                ) {

                    setSuccess(
                        t("Usuário criado com sucesso.")
                    );
                    onCreated(
                        { ...response.data.user, email: email.trim() || null },
                        response.data.initial_password ?? null,
                    );


                    setUsername("");
                    setName("");
                    setEmail("");
                    setSecondFactor("totp");


                    await carregarUsuarios();

                } else {

                    setError(
                        response.data?.message ||
                        t("Não foi possível criar o usuário.")
                    );
                }

            } catch (err) {

                console.error(
                    "Erro ao criar usuário:",
                    err
                );


                setError(getApiErrorMessage(err, t("Não foi possível criar o usuário.")));
            } finally {
                setCreating(false);
            }
        };


    // ========================================================
    // EXCLUIR USUÁRIO
    // ========================================================

    const excluirUsuario =
        async (
            userId: number,
            onDeleted?: (
                userId: number
            ) => void
        ) => {

            if (!canDeleteUsers) {
                setError(t("Você não possui permissão para excluir usuários."));
                return;
            }

            const confirmar = await confirm({
                title: t("Excluir usuário?"),
                description: t("O acesso será removido, mas registros históricos devem continuar identificando o autor das operações."),
                confirmLabel: t("Excluir usuário"),
                tone: "danger",
            });


            if (!confirmar) {
                return;
            }


            setError("");
            setSuccess("");


            try {

                await api.delete(
                    `/auth/users/${userId}`
                );


                setSuccess(
                    t("Usuário excluído com sucesso.")
                );


                // Permite que os hooks especializados limpem
                // seus estados caso necessário.
                if (onDeleted) {

                    onDeleted(
                        userId
                    );
                }


                await carregarUsuarios();

            } catch (err) {

                console.error(
                    "Erro ao excluir usuário:",
                    err
                );


                setError(getApiErrorMessage(err, t("Não foi possível excluir o usuário.")));
            }
        };


    // ========================================================
    // ATIVAR / DESATIVAR USUÁRIO
    // ========================================================

    const alterarStatusUsuario =
        async (
            user: User
        ) => {

            if (!canEditUsers) {
                setError(t("Você não possui permissão para alterar o status de usuários."));
                return;
            }

            const novoStatus =
                user.is_active !== 1;


            const confirmar = await confirm({
                title: `${novoStatus ? t("Ativar") : t("Desativar")} “${user.name}”?`,
                description: novoStatus
                    ? t("O usuário poderá voltar a iniciar sessão conforme seus perfis de acesso.")
                    : t("As sessões e novos acessos deste usuário serão restringidos conforme a política do Control Room."),
                confirmLabel: novoStatus ? t("Ativar usuário") : t("Desativar usuário"),
                tone: novoStatus ? "default" : "danger",
            });


            if (!confirmar) {
                return;
            }


            setError("");
            setSuccess("");


            try {

                await api.patch(
                    `/auth/users/${user.id}/status`,
                    {
                        is_active:
                            novoStatus,
                    }
                );


                setSuccess(
                    novoStatus
                        ? t("Usuário ativado com sucesso.")
                        : t("Usuário desativado com sucesso.")
                );


                await carregarUsuarios();

            } catch (err) {

                console.error(
                    "Erro ao alterar status do usuário:",
                    err
                );


                setError(getApiErrorMessage(err, t("Não foi possível alterar o status do usuário.")));
            }
        };


    // ========================================================
    // CONTRATO PÚBLICO
    // ========================================================

    return {
        users,
        permissions,
        permissionsLoaded,
        loading,

        error,
        success,
        setError,
        setSuccess,

        username,
        setUsername,

        name,
        setName,

        email,
        setEmail,
        secondFactor,
        setSecondFactor,

        roles,

        selectedRoleId,
        setSelectedRoleId,

        carregarUsuarios,
        creating,
        criarUsuario,
        excluirUsuario,
        alterarStatusUsuario,
    };
}
