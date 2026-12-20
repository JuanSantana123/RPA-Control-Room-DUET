// ============================================================
// SAVANNAZ CORE - ROLES - PERMISSIONS PANEL
// ============================================================
//
// Painel visual de configuração das permissões de uma Role.
//
// Responsabilidade:
// - apresentar a Role selecionada;
// - apresentar catálogo agrupado por recurso;
// - marcar permissões selecionadas;
// - encaminhar alterações de checkbox;
// - encaminhar solicitação de salvamento;
// - apresentar loading e estados vazios;
// - apresentar orientação quando nenhuma Role estiver selecionada.
//
// Este componente NÃO:
// - busca permissões;
// - persiste permissões;
// - executa chamadas HTTP;
// - altera diretamente regras de autorização.
//
// Toda operação é recebida através de props/callbacks.
// ============================================================

import type {
    Permission,
    Role,
} from "../../types/roles";

import { PanelSkeleton }
    from "../ui/Skeletons";
import { LockKeyhole, ShieldCheck } from "lucide-react";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import AccessModeBadge from "../ui/AccessModeBadge";
import { Switch } from "../ui/Switch";
import { t } from "../../i18n/index.ts";
import { permissionActionLabel, permissionResourceLabel } from "../../utils/permissionLabels.ts";


// ============================================================
// PROPS
// ============================================================

interface RolePermissionsPanelProps {
    canEdit: boolean;

    selectedRole:
        Role | null;

    permissions:
        Permission[];

    permissionsByResource:
        Record<
            string,
            Permission[]
        >;

    selectedPermissions:
        number[];

    loadingPermissions:
        boolean;

    savingPermissions:
        boolean;

    onTogglePermission:
        (permissionId: number) => void;

    onSave:
        () => void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function RolePermissionsPanel({
    canEdit,
    selectedRole,
    permissions,
    permissionsByResource,
    selectedPermissions,
    loadingPermissions,
    savingPermissions,
    onTogglePermission,
    onSave,
}: RolePermissionsPanelProps) {

    // ========================================================
    // NENHUMA ROLE SELECIONADA
    // ========================================================

    if (!selectedRole) {

        return (
            <section className="roles-panel permissions-panel">

                <EmptyState
                    fill
                    icon={<ShieldCheck />}
                    title={t("Selecione um perfil")}
                    description={t("Escolha um perfil para consultar e configurar suas permissões.")}
                />

            </section>
        );
    }


    // ========================================================
    // ROLE SELECIONADA
    // ========================================================

    return (
        <section className="roles-panel permissions-panel">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <div className="permissions-panel-header ui-panel-header">

                <div className="permissions-panel-heading ui-panel-header__identity">

                    <div className="permissions-panel-icon ui-panel-header__icon">
                        <ShieldCheck size={18} strokeWidth={1.8} aria-hidden="true" />
                    </div>


                    <div className="ui-panel-header__copy">

                        <h2>
                            {selectedRole.name}
                        </h2>

                        <p>
                            {canEdit
                                ? t("Configure as permissões deste perfil")
                                : t("Consulte as permissões efetivas deste perfil")}
                        </p>

                    </div>

                </div>


                {!canEdit && <AccessModeBadge />}

                {canEdit && permissions.length > 0 && (

                    <Button
                        variant="primary"
                        busy={savingPermissions}
                        loadingLabel={t("Salvando permissões")}
                        onClick={onSave}
                    >
                        {t("Salvar permissões")}
                    </Button>

                )}

            </div>


            {/* ==================================================
                CONTEÚDO
                ================================================== */}

            {loadingPermissions ? (
                <PanelSkeleton lines={5} />

            ) : permissions.length === 0 ? (

                <EmptyState
                    fill
                    icon={<LockKeyhole />}
                    title={t("Nenhuma permissão disponível")}
                    description={t("O Control Room não retornou permissões configuráveis para este perfil.")}
                />

            ) : (

                <div className="permissions-content">

                    {Object.entries(
                        permissionsByResource
                    ).map(
                        ([
                            resource,
                            resourcePermissions,
                        ]) => (

                            <div
                                key={resource}
                                className="permission-resource-group"
                            >

                                {/* ==============================
                                    RECURSO
                                    ============================== */}

                                <div className="permission-resource-header">

                                    <h3>
                                        {permissionResourceLabel(resource)}
                                    </h3>

                                    <span className="permission-resource-count">
                                        {resourcePermissions.length === 1 ? t("{n} permissão", { n: 1 }) : t("{n} permissões", { n: resourcePermissions.length })}
                                    </span>

                                </div>


                                {/* ==============================
                                    PERMISSÕES
                                    ============================== */}

                                <div className="permission-list">

                                    {resourcePermissions.map(
                                        (permission) => (

                                            <div
                                                key={
                                                    permission.id
                                                }
                                                className="permission-item"
                                            >

                                                <Switch
                                                    compact
                                                    label={permissionActionLabel(permission.action)}
                                                    checked={selectedPermissions.includes(permission.id)}
                                                    disabled={!canEdit}
                                                    onChange={() => onTogglePermission(permission.id)}
                                                />

                                            </div>

                                        )
                                    )}

                                </div>

                            </div>

                        )
                    )}

                </div>

            )}

        </section>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default RolePermissionsPanel;
