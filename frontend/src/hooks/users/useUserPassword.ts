// ============================================================
// SAVANNAZ CORE - USERS - PASSWORD HOOK
// ============================================================
//
// Hook responsável exclusivamente pela alteração de senha.
//
// Responsabilidade:
// - selecionar usuário;
// - controlar nova senha e confirmação;
// - validar campos;
// - persistir nova senha;
// - cancelar a operação.
//
// Integração:
// - PUT /auth/users/{user_id}/password
//
// Este hook NÃO:
// - autentica o usuário;
// - cria usuários;
// - edita Roles;
// - renderiza formulário.
// ============================================================

import {
    useState,
} from "react";

import api
    from "../../services/api";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { useAuth } from "../../context/useAuth";

import type {
    User,
} from "../../types/users";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface UseUserPasswordProps {
    setError:
        (message: string) => void;

    setSuccess:
        (message: string) => void;
}


// ============================================================
// HOOK
// ============================================================

export function useUserPassword({
    setError,
    setSuccess,
}: UseUserPasswordProps) {

    const { can } = useAuth();

    const [
        changingPasswordUserId,
        setChangingPasswordUserId,
    ] = useState<number | null>(
        null
    );


    const [
        newPassword,
        setNewPassword,
    ] = useState("");


    const [
        confirmNewPassword,
        setConfirmNewPassword,
    ] = useState("");


    // ========================================================
    // INICIAR ALTERAÇÃO
    // ========================================================

    const iniciarAlteracaoSenha =
        (
            user: User
        ) => {

            if (!can("Users:edit")) {
                setError(t("Você não possui permissão para alterar a senha deste usuário."));
                return;
            }

            setChangingPasswordUserId(
                user.id
            );

            setNewPassword("");
            setConfirmNewPassword("");

            setError("");
            setSuccess("");
        };


    // ========================================================
    // CANCELAR
    // ========================================================

    const cancelarAlteracaoSenha =
        () => {

            setChangingPasswordUserId(
                null
            );

            setNewPassword("");
            setConfirmNewPassword("");
        };


    // ========================================================
    // SALVAR NOVA SENHA
    // ========================================================

    const salvarNovaSenha =
        async () => {

            if (!can("Users:edit")) {
                setError(t("Você não possui permissão para alterar a senha deste usuário."));
                return;
            }

            if (
                changingPasswordUserId ===
                null
            ) {
                return;
            }


            setError("");
            setSuccess("");


            if (!newPassword) {

                setError(
                    t("Informe a nova senha.")
                );

                return;
            }


            if (!confirmNewPassword) {

                setError(
                    t("Confirme a nova senha.")
                );

                return;
            }


            if (
                newPassword !==
                confirmNewPassword
            ) {

                setError(
                    t("As senhas não coincidem.")
                );

                return;
            }


            try {

                const response = await api.put(
                    `/auth/users/${changingPasswordUserId}/password`,
                    {
                        new_password: newPassword
                    }
                );

                // O backend pode responder HTTP 200 com status funcional "error".
                // Portanto, não devemos considerar apenas o código HTTP.
                if (response.data?.status !== "success") {
                    setError(
                        response.data?.message ||
                        t("Não foi possível alterar a senha do usuário.")
                    );

                    return;
                }

                setSuccess(
                    t("Senha do usuário alterada com sucesso.")
                );


                setChangingPasswordUserId(
                    null
                );

                setNewPassword("");
                setConfirmNewPassword("");

            } catch (err) {

                console.error(
                    "Erro ao alterar senha do usuário:",
                    err
                );


                setError(getApiErrorMessage(err, t("Não foi possível alterar a senha do usuário.")));
            }
        };


    return {
        changingPasswordUserId,

        newPassword,
        setNewPassword,

        confirmNewPassword,
        setConfirmNewPassword,

        iniciarAlteracaoSenha,
        cancelarAlteracaoSenha,
        salvarNovaSenha,
    };
}
