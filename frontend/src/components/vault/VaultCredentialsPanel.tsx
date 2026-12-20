// ============================================================
// SAVANNAZ CORE - VAULT - CREDENTIALS PANEL
// ============================================================
//
// Painel principal das credenciais da pasta selecionada.
//
// Responsabilidade:
// - identificar a pasta atual;
// - controlar visualmente disponibilidade de "Nova credencial";
// - renderizar formulário de criação;
// - renderizar formulário de edição;
// - apresentar loading / vazio / lista;
// - compor VaultCredentialCard.
//
// REGRA EXISTENTE:
// O botão "Nova credencial" somente aparece quando existe uma
// pasta selecionada e ela NÃO é uma pasta raiz.
//
// selectedFolder.parent_id !== null
//
// Este componente NÃO:
// - executa HTTP;
// - implementa validações;
// - controla segredos;
// - persiste alterações.
// ============================================================

import VaultCredentialCard
    from "./VaultCredentialCard";

import VaultCredentialCreateForm
    from "./VaultCredentialCreateForm";

import VaultCredentialEditForm
    from "./VaultCredentialEditForm";

import { CardGridSkeleton }
    from "../ui/Skeletons";
import { KeyRound, MousePointer2, RefreshCw, Search } from "lucide-react";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import SearchField from "../ui/SearchField";
import AccessModeBadge from "../ui/AccessModeBadge";
import PanelHeader from "../ui/PanelHeader";
import { useMemo, useState } from "react";

import type {
    EditCredentialField,
    NewCredentialField,
    VaultCredential,
    VaultFolder,
} from "../../types/vault";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface VaultCredentialsPanelProps {
    selectedFolder:
        VaultFolder | null;

    credentials:
        VaultCredential[];

    loadingCredentials:
        boolean;

    refreshingCredentials: boolean;
    lastUpdatedAt: Date | null;
    onRefresh: () => void | Promise<void>;
    canCreate: boolean;
    canEdit: boolean;
    canDelete: boolean;


    // --------------------------------------------------------
    // CRIAÇÃO
    // --------------------------------------------------------

    showNewCredentialForm:
        boolean;

    newCredentialName:
        string;

    setNewCredentialName:
        (value: string) => void;

    newCredentialFields:
        NewCredentialField[];

    creatingCredential:
        boolean;

    onOpenCreate:
        () => void;

    onUpdateCreateField:
        (
            index: number,
            property:
                keyof NewCredentialField,
            value:
                string | boolean
        ) => void;

    onAddCreateField:
        () => void;

    onRemoveCreateField:
        (index: number) => void;

    onSaveCreate:
        () => void | Promise<void>;

    onCancelCreate:
        () => void;


    // --------------------------------------------------------
    // EDIÇÃO
    // --------------------------------------------------------

    editingCredential:
        VaultCredential | null;

    editCredentialFields:
        EditCredentialField[];

    updatingCredential:
        boolean;

    onEdit:
        (credential: VaultCredential) =>
            void;

    onUpdateEditField:
        (
            index: number,
            property:
                keyof EditCredentialField,
            value:
                string | boolean
        ) => void;

    onAddEditField:
        () => void;

    onRemoveEditField:
        (index: number) => void;

    onSaveEdit:
        () => void | Promise<void>;

    onCancelEdit:
        () => void;


    // --------------------------------------------------------
    // EXCLUSÃO
    // --------------------------------------------------------

    onDelete:
        (credential: VaultCredential) =>
            void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function VaultCredentialsPanel({
    selectedFolder,
    credentials,
    loadingCredentials,
    refreshingCredentials,
    lastUpdatedAt,
    onRefresh,
    canCreate,
    canEdit,
    canDelete,

    showNewCredentialForm,
    newCredentialName,
    setNewCredentialName,
    newCredentialFields,
    creatingCredential,
    onOpenCreate,
    onUpdateCreateField,
    onAddCreateField,
    onRemoveCreateField,
    onSaveCreate,
    onCancelCreate,

    editingCredential,
    editCredentialFields,
    updatingCredential,
    onEdit,
    onUpdateEditField,
    onAddEditField,
    onRemoveEditField,
    onSaveEdit,
    onCancelEdit,

    onDelete,
}: VaultCredentialsPanelProps) {

    const [search, setSearch] = useState({ folderId: null as number | null, value: "" });
    const selectedFolderId = selectedFolder?.id ?? null;
    const query = search.folderId === selectedFolderId ? search.value : "";
    const setQuery = (value: string) => setSearch({ folderId: selectedFolderId, value });
    const filteredCredentials = useMemo(() => {
        const normalized = query.trim().toLocaleLowerCase("pt-BR");
        if (!normalized) return credentials;
        return credentials.filter((credential) =>
            credential.name.toLocaleLowerCase("pt-BR").includes(normalized)
            || credential.fields.some((field) =>
                !field.is_secret
                && (`${field.name} ${field.value}`).toLocaleLowerCase("pt-BR").includes(normalized),
            ),
        );
    }, [credentials, query]);

    const secretFieldCount = credentials.reduce(
        (total, credential) => total + credential.fields.filter((field) => field.is_secret).length,
        0,
    );

    return (
        <section className="vault-credentials-panel">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <PanelHeader
                icon={<KeyRound />}
                title={selectedFolder ? t("Credenciais — {name}", { name: selectedFolder.name }) : t("Credenciais")}
                description={selectedFolder && !loadingCredentials
                    ? `${credentials.length} ${credentials.length === 1 ? t("credencial") : t("credenciais")} · ${secretFieldCount} ${secretFieldCount === 1 ? t("segredo protegido") : t("segredos protegidos")}`
                    : t("Selecione uma pasta para consultar suas credenciais.")}
                actions={(
                    <>
                        {!canCreate && !canEdit && !canDelete && <AccessModeBadge />}
                        {canCreate && selectedFolder && selectedFolder.parent_id !== null && (
                            <Button onClick={onOpenCreate}>
                                <KeyRound size={15} strokeWidth={1.9} aria-hidden="true" />
                                {t("Nova credencial")}
                            </Button>
                        )}
                    </>
                )}
            />

            {selectedFolder && (
                <div className="vault-credentials-toolbar">
                    <SearchField
                        label={t("Buscar credenciais de automação")}
                        containerClassName="vault-credentials-search"
                        value={query}
                        placeholder={t("Buscar por nome ou campo não secreto...")}
                        clearLabel={t("Limpar busca de credenciais")}
                        onValueChange={setQuery}
                    />
                    <div className="vault-credentials-refresh">
                        {lastUpdatedAt && (
                            <span title={lastUpdatedAt.toLocaleString(intlLocale())}>
                                {t("Atualizado às {hora}", { hora: lastUpdatedAt.toLocaleTimeString(intlLocale(), { hour: "2-digit", minute: "2-digit" }) })}
                            </span>
                        )}
                        <Button
                            variant="secondary"
                            size="sm"
                            busy={refreshingCredentials}
                            loadingLabel={t("Atualizando credenciais")}
                            disabled={loadingCredentials}
                            onClick={() => void onRefresh()}
                        >
                            <RefreshCw size={15} aria-hidden="true" />
                            {t("Atualizar")}
                        </Button>
                    </div>
                </div>
            )}


            {/* ==================================================
                CRIAÇÃO
                ================================================== */}

            {showNewCredentialForm && (

                <VaultCredentialCreateForm
                    name={
                        newCredentialName
                    }
                    setName={
                        setNewCredentialName
                    }
                    fields={
                        newCredentialFields
                    }
                    creating={
                        creatingCredential
                    }
                    onUpdateField={
                        onUpdateCreateField
                    }
                    onAddField={
                        onAddCreateField
                    }
                    onRemoveField={
                        onRemoveCreateField
                    }
                    onSave={
                        onSaveCreate
                    }
                    onCancel={
                        onCancelCreate
                    }
                />

            )}


            {/* ==================================================
                EDIÇÃO
                ================================================== */}

            {editingCredential && (

                <VaultCredentialEditForm
                    credential={
                        editingCredential
                    }
                    fields={
                        editCredentialFields
                    }
                    updating={
                        updatingCredential
                    }
                    onUpdateField={
                        onUpdateEditField
                    }
                    onAddField={
                        onAddEditField
                    }
                    onRemoveField={
                        onRemoveEditField
                    }
                    onSave={
                        onSaveEdit
                    }
                    onCancel={
                        onCancelEdit
                    }
                />

            )}


            {/* ==================================================
                LISTA
                ================================================== */}

            {!selectedFolder ? (

                <EmptyState
                    compact
                    fill
                    icon={<MousePointer2 />}
                    title={t("Selecione uma pasta")}
                    description={t("Escolha uma pasta ao lado para visualizar e administrar suas credenciais.")}
                />

            ) : loadingCredentials ? (
                <CardGridSkeleton count={3} />

            ) : credentials.length === 0 ? (

                <EmptyState
                    compact
                    fill
                    icon={<KeyRound />}
                    title={t("Nenhuma credencial nesta pasta")}
                    description={canCreate
                        ? t("Adicione a primeira credencial para disponibilizá-la às automações autorizadas.")
                        : t("Esta pasta ainda não possui credenciais. Seu perfil tem acesso somente para consulta.")}
                    action={canCreate ? <Button size="sm" onClick={onOpenCreate}>{t("Nova credencial")}</Button> : undefined}
                />

            ) : filteredCredentials.length === 0 ? (

                <EmptyState
                    compact
                    fill
                    icon={<Search />}
                    title={t("Nenhuma credencial encontrada")}
                    description={t("A busca considera o nome e apenas campos não secretos desta pasta.")}
                    action={<Button size="sm" onClick={() => setQuery("")}>{t("Limpar busca")}</Button>}
                />

            ) : (

                <div className="vault-credentials-list">

                    {filteredCredentials.map(
                        (credential) => (

                            <VaultCredentialCard
                                key={
                                    credential.id
                                }
                                credential={
                                    credential
                                }
                                canEdit={canEdit}
                                canDelete={canDelete}
                                onEdit={
                                    onEdit
                                }
                                onDelete={
                                    onDelete
                                }
                            />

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

export default VaultCredentialsPanel;
