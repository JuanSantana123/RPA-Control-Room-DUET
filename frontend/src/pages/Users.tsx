// ============================================================
// SAVANNAZ CORE - USERS PAGE
// ============================================================
//
// Página principal da gestão de usuários do Control Room.
//
// Responsabilidade:
// - compor a interface de usuários;
// - conectar os hooks especializados aos componentes visuais;
// - respeitar as permissões efetivas do usuário logado;
// - coordenar criação, edição de Roles, alteração de senha,
//   exclusão e ativação/desativação.
//
// Arquitetura:
//
// Users
//   │
//   ├── useUsersData
//   │     ├── permissões do usuário logado
//   │     ├── listagem
//   │     ├── criação
//   │     ├── exclusão
//   │     └── ativação/desativação
//   │
//   ├── useUserRoles
//   │     └── edição das Roles do usuário
//   │
//   ├── useUserPassword
//   │     └── alteração de senha
//   │
//   ├── UsersHeader
//   ├── UserCreatePanel
//   ├── UserRolesEditPanel
//   ├── UserPasswordPanel
//   └── UsersTable
//         └── UserRow
//
// Esta página NÃO:
// - executa chamadas HTTP diretamente;
// - implementa regras de CRUD;
// - manipula diretamente os checkboxes de Roles;
// - valida ou altera senhas;
// - renderiza individualmente as linhas da tabela.
//
// A página funciona como camada de composição.
// ============================================================

import UsersHeader
    from "../components/users/UsersHeader";

import UserCreatePanel
    from "../components/users/UserCreatePanel";

import UserRolesEditPanel
    from "../components/users/UserRolesEditPanel";

import UserPasswordPanel
    from "../components/users/UserPasswordPanel";

import UserSignInPanel
    from "../components/users/UserSignInPanel";
import UsersTable
    from "../components/users/UsersTable";

import {
    useUsersData,
} from "../hooks/users/useUsersData";

import {
    useUserRoles,
} from "../hooks/users/useUserRoles";

import {
    useUserPassword,
} from "../hooks/users/useUserPassword";
import { useInitialPassword } from "../hooks/users/useInitialPassword";
import InitialPasswordDialog from "../components/users/InitialPasswordDialog";
import { useUserSignIn } from "../hooks/users/useUserSignIn";
import { CircleCheck, TriangleAlert } from "lucide-react";
import { useAuth } from "../context/useAuth";


// ============================================================
// PÁGINA DE USUÁRIOS
// ============================================================

function Users() {

    const { can } = useAuth();
    const canCreateUsers = can("Users:create");
    const canEditUsers = can("Users:edit");
    const canDeleteUsers = can("Users:delete");
    const canViewUsers = can("Users:view");

    // ========================================================
    // DADOS PRINCIPAIS
    // ========================================================
    //
    // Responsável por:
    // - usuários;
    // - permissões;
    // - Roles disponíveis;
    // - criação;
    // - exclusão;
    // - ativação/desativação;
    // - mensagens globais.
    // ========================================================

    const {
        users,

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
    } = useUsersData();


    // ========================================================
    // EDIÇÃO DE ROLES
    // ========================================================

    const {
        editingUserId,
        editingRoleIds,

        iniciarEdicaoRoles,
        alternarRole,
        cancelarEdicaoRoles,
        salvarRolesUsuario,

        handleUserDeleted,
    } = useUserRoles({
        setError,
        setSuccess,
        reloadUsers:
            carregarUsuarios,
    });


    // ========================================================
    // ALTERAÇÃO DE SENHA
    // ========================================================

    const {
        changingPasswordUserId,

        newPassword,
        setNewPassword,

        confirmNewPassword,
        setConfirmNewPassword,

        iniciarAlteracaoSenha,
        cancelarAlteracaoSenha,
        salvarNovaSenha,
    } = useUserPassword({
        setError,
        setSuccess,
    });


    // ========================================================
    // EXCLUSÃO
    // ========================================================
    //
    // A exclusão pertence a useUsersData.
    //
    // Após a exclusão, notificamos useUserRoles para preservar
    // o comportamento anterior: se o usuário removido estiver
    // com suas Roles em edição, o modo de edição é encerrado.
    // ========================================================

    const {
        signInUser, startSignInEdit, cancelSignInEdit, saveSignIn,
        signInEmail, setSignInEmail, signInFactor, setSignInFactor,
        savingSignIn, emailReady,
    } = useUserSignIn({ setError, setSuccess, reloadUsers: carregarUsuarios });

    const {
        initialPasswordDialog, handleCreated, openInitialPassword,
        issueInitialPassword, closeInitialPassword,
    } = useInitialPassword({ canEdit: canEditUsers, setError, setSuccess, reloadUsers: carregarUsuarios });

    const handleDeleteUser =
        async (
            userId: number
        ) => {

            await excluirUsuario(
                userId,
                handleUserDeleted
            );
        };


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div className="users-page">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <UsersHeader
                readOnly={!canCreateUsers && !canEditUsers && !canDeleteUsers}
            />


            {/* ==================================================
                MENSAGENS GLOBAIS
                ================================================== */}

            {error && (

                <div className="users-alert users-alert-error">

                    <TriangleAlert size={18} strokeWidth={1.8} aria-hidden="true" />

                    <span>
                        {error}
                    </span>

                </div>

            )}


            {success && (

                <div className="users-alert users-alert-success">

                    <CircleCheck size={18} strokeWidth={1.8} aria-hidden="true" />

                    <span>
                        {success}
                    </span>

                </div>

            )}


            {/* ==================================================
                CRIAÇÃO DE USUÁRIO
                ==================================================
                
                Preserva a regra atual:
                
                - permissões precisam estar carregadas;
                - usuário precisa possuir Users:create.
                ================================================== */}

            {permissionsLoaded &&
                canCreateUsers && (

                    <UserCreatePanel
                        username={
                            username
                        }
                        setUsername={
                            setUsername
                        }
                        name={
                            name
                        }
                        setName={
                            setName
                        }
                        email={email}
                        setEmail={setEmail}
                        secondFactor={secondFactor}
                        setSecondFactor={setSecondFactor}
                        emailReady={emailReady}
                        roles={
                            roles
                        }
                        selectedRoleId={
                            selectedRoleId
                        }
                        setSelectedRoleId={
                            setSelectedRoleId
                        }
                        creating={creating}
                        onCreate={() => criarUsuario(handleCreated)}
                    />

                )}


            {/* ==================================================
                EDIÇÃO DE ROLES
                ================================================== */}

            {canEditUsers && editingUserId !== null && (

                <UserRolesEditPanel
                    roles={
                        roles
                    }
                    editingRoleIds={
                        editingRoleIds
                    }
                    onToggleRole={
                        alternarRole
                    }
                    onCancel={
                        cancelarEdicaoRoles
                    }
                    onSave={
                        salvarRolesUsuario
                    }
                />

            )}


            {/* ==================================================
                ALTERAÇÃO DE SENHA
                ================================================== */}

            {canEditUsers && changingPasswordUserId !== null && (

                <UserPasswordPanel
                    newPassword={
                        newPassword
                    }
                    setNewPassword={
                        setNewPassword
                    }
                    confirmNewPassword={
                        confirmNewPassword
                    }
                    setConfirmNewPassword={
                        setConfirmNewPassword
                    }
                    onCancel={
                        cancelarAlteracaoSenha
                    }
                    onSave={
                        salvarNovaSenha
                    }
                />

            )}

            {canEditUsers && signInUser !== null && (
                <UserSignInPanel
                    user={signInUser}
                    email={signInEmail}
                    setEmail={setSignInEmail}
                    secondFactor={signInFactor}
                    setSecondFactor={setSignInFactor}
                    emailReady={emailReady}
                    saving={savingSignIn}
                    onCancel={cancelSignInEdit}
                    onSave={saveSignIn}
                />
            )}


            {/* ==================================================
                LISTA DE USUÁRIOS
                ==================================================
                
                Preserva a regra atual:
                
                - permissões precisam estar carregadas;
                - usuário precisa possuir Users:view.
                ================================================== */}

            {permissionsLoaded &&
                canViewUsers && (

                    <UsersTable
                        canEdit={canEditUsers}
                        canDelete={canDeleteUsers}
                        users={
                            users
                        }
                        loading={
                            loading
                        }
                        onEditRoles={
                            iniciarEdicaoRoles
                        }
                        onChangePassword={
                            iniciarAlteracaoSenha
                        }
                        onEditSignIn={startSignInEdit}
                        onInitialPassword={openInitialPassword}
                        onDelete={
                            handleDeleteUser
                        }
                        onChangeStatus={
                            alterarStatusUsuario
                        }
                    />
                )}

            {initialPasswordDialog && (
                <InitialPasswordDialog
                    target={initialPasswordDialog.target}
                    result={initialPasswordDialog.result}
                    emailReady={emailReady}
                    onIssue={issueInitialPassword}
                    onClose={closeInitialPassword}
                />
            )}

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default Users;
