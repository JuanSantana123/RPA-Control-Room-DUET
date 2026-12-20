// ============================================================
// SAVANNAZ CORE - USERS - USER ROW
// ============================================================
//
// Representação visual de um usuário na tabela.
//
// Responsabilidade:
// - apresentar identidade;
// - apresentar ID;
// - apresentar Roles;
// - apresentar status;
// - disponibilizar ações permitidas.
//
// As ações são condicionadas pelas permissões efetivas
// recebidas da página.
//
// Este componente NÃO:
// - modifica usuários;
// - executa chamadas HTTP;
// - decide permissões do usuário logado;
// - controla formulários de edição.
// ============================================================

import type {
    User,
} from "../../types/users";
import { Button } from "../ui/Button";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface UserRowProps {
    canEdit: boolean;

    canDelete: boolean;

    user:
        User;

    onEditRoles:
        (user: User) => void;

    onChangePassword:
        (user: User) => void;

    onEditSignIn: (user: User) => void;
    onInitialPassword: (user: User) => void;

    onDelete:
        (userId: number) => void | Promise<void>;

    onChangeStatus:
        (user: User) => void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function UserRow({
    canEdit,
    canDelete,
    user,
    onEditRoles,
    onChangePassword,
    onEditSignIn,
    onInitialPassword,
    onDelete,
    onChangeStatus,
}: UserRowProps) {

    return (
        <tr>

            {/* ==================================================
                IDENTIDADE
                ================================================== */}

            <td>

                <div className="users-identity">

                    <div className="users-avatar">

                        {user.name
                            ? user.name
                                .substring(
                                    0,
                                    2
                                )
                                .toUpperCase()
                            : "US"
                        }

                    </div>


                    <div className="users-identity-info">

                        <p className="users-identity-name">
                            {user.name}
                        </p>

                        <span className="users-identity-username">
                            @{user.username}
                        </span>

                        <span className="users-identity-username" title={user.email ?? undefined}>
                            {user.second_factor === "email" ? t("Código por e-mail") : t("Autenticador")}
                            {user.email ? ` · ${user.email}` : ""}
                        </span>

                    </div>

                </div>

            </td>


            {/* ==================================================
                ID
                ================================================== */}

            <td>
                #{user.id}
            </td>


            {/* ==================================================
                ROLES
                ================================================== */}

            <td>

                {user.roles &&
                user.roles.length > 0 ? (

                    <div className="users-role-badges">

                        {user.roles.map(
                            (role) => (

                                <span
                                    key={role.id}
                                    className="users-role-badge"
                                >
                                    {role.name}
                                </span>

                            )
                        )}

                    </div>

                ) : (

                    <span className="users-no-role">
                        {t("Nenhum perfil")}
                    </span>

                )}

            </td>


            {/* ==================================================
                STATUS
                ================================================== */}

            <td>

                <div className="users-status-group">
                <span
                    className={`users-status ${
                        user.is_active === 1
                            ? "users-status-active"
                            : "users-status-inactive"
                    }`}
                >
                    {user.is_active === 1
                        ? t("Ativo")
                        : t("Inativo")
                    }
                </span>

                {user.first_access && (
                    <span className="users-status users-status-pending">
                        {user.first_access === "expired"
                            ? t("Senha inicial vencida")
                            : t("Aguardando primeiro acesso")}
                    </span>
                )}
                </div>

            </td>


            {/* ==================================================
                AÇÕES
                ================================================== */}

            <td>

                <div className="users-actions">

                    {canEdit && user.first_access && user.is_active === 1 && (
                        <Button
                            variant="primary"
                            size="sm"
                            onClick={() => onInitialPassword(user)}
                        >
                            {t("Reenviar senha inicial")}
                        </Button>
                    )}

                    {canEdit && (

                        <Button
                            variant="secondary"
                            size="sm"
                            onClick={() =>
                                onEditRoles(
                                    user
                                )
                            }
                        >
                            {t("Editar perfis")}
                        </Button>

                    )}


                    {canEdit && (

                        <Button
                            variant="secondary"
                            size="sm"
                            onClick={() =>
                                onChangePassword(
                                    user
                                )
                            }
                        >
                            {t("Alterar senha")}
                        </Button>

                    )}

                    {canEdit && (
                        <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => onEditSignIn(user)}
                        >
                            {t("Forma de acesso")}
                        </Button>
                    )}


                    {canDelete && (

                        <Button
                            variant="danger"
                            size="sm"
                            onClick={() =>
                                onDelete(
                                    user.id
                                )
                            }
                        >
                            {t("Excluir")}
                        </Button>

                    )}


                    {canEdit && (

                        <Button
                            variant={user.is_active === 1 ? "secondary" : "primary"}
                            size="sm"
                            onClick={() =>
                                onChangeStatus(
                                    user
                                )
                            }
                        >
                            {user.is_active === 1
                                ? t("Desativar")
                                : t("Ativar")
                            }
                        </Button>

                    )}

                    {!canEdit && !canDelete && (
                        <span className="users-actions-readonly">{t("Consulta")}</span>
                    )}

                </div>

            </td>

        </tr>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default UserRow;
