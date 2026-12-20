// ============================================================
// SAVANNAZ CORE - USERS - ROLE EDIT PANEL
// ============================================================
//
// Painel visual para alteração das Roles de um usuário.
//
// Responsabilidade:
// - apresentar as Roles disponíveis;
// - indicar as Roles atualmente selecionadas;
// - encaminhar marcação/desmarcação;
// - permitir salvar ou cancelar.
//
// Este componente NÃO:
// - executa PUT;
// - busca usuários;
// - carrega Roles;
// - controla mensagens globais.
//
// A persistência pertence ao hook useUserRoles.
// ============================================================

import type {
    UserAvailableRole,
} from "../../types/users";
import { ShieldCheck } from "lucide-react";
import { Button } from "../ui/Button";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface UserRolesEditPanelProps {
    roles:
        UserAvailableRole[];

    editingRoleIds:
        number[];

    onToggleRole:
        (roleId: number) => void;

    onCancel:
        () => void;

    onSave:
        () => void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function UserRolesEditPanel({
    roles,
    editingRoleIds,
    onToggleRole,
    onCancel,
    onSave,
}: UserRolesEditPanelProps) {

    return (
        <section className="users-panel users-edit-panel">

            <div className="users-panel-header ui-panel-header">

                <div className="users-panel-heading ui-panel-header__identity">

                    <div className="users-panel-icon ui-panel-header__icon">
                        <ShieldCheck size={18} strokeWidth={1.8} aria-hidden="true" />
                    </div>

                    <div className="ui-panel-header__copy">

                        <h2>
                            {t("Editar perfis do usuário")}
                        </h2>

                        <p>
                            {t("Atualize os perfis de acesso associados")}
                        </p>

                    </div>

                </div>

            </div>


            <div className="users-edit-content">

                <p className="users-edit-description">
                    {t("Selecione os perfis que este usuário deverá possuir.")}
                </p>


                <div className="users-role-selection">

                    {roles.map(
                        (role) => (

                            <label
                                key={role.id}
                                className="users-role-option"
                            >

                                <input
                                    type="checkbox"
                                    checked={
                                        editingRoleIds.includes(
                                            role.id
                                        )
                                    }
                                    onChange={() =>
                                        onToggleRole(
                                            role.id
                                        )
                                    }
                                />

                                <span>
                                    {role.name}
                                </span>

                            </label>

                        )
                    )}

                </div>


                <div className="users-edit-actions">

                    <Button
                        onClick={onCancel}
                    >
                        {t("Cancelar")}
                    </Button>

                    <Button
                        variant="primary"
                        onClick={onSave}
                    >
                        {t("Salvar perfis")}
                    </Button>

                </div>

            </div>

        </section>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default UserRolesEditPanel;
