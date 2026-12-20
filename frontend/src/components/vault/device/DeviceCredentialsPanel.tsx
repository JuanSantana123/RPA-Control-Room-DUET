// ============================================================
// SAVANNAZ CORE - DEVICE CREDENTIALS PANEL
// ============================================================
//
// Painel de composição das Credenciais de Dispositivo.
//
// RESPONSABILIDADE:
//
// - compor toolbar, formulário, estados e lista;
// - utilizar o hook de CRUD;
// - utilizar o hook do fluxo de formulário;
// - aplicar filtro visual por nome/domínio/usuário;
// - confirmar exclusão antes de delegar ao hook.
//
// ESTE COMPONENTE NÃO:
//
// - chama Axios diretamente;
// - conhece endpoints HTTP;
// - criptografa/descriptografa senha;
// - conhece pastas das Credenciais de Automação;
// - conhece associação Agent ↔ credencial;
// - implementa regras do backend.
//
// Arquitetura:
//
// DeviceCredentialsPanel
//     ├── useDeviceCredentials
//     ├── useDeviceCredentialForm
//     ├── DeviceCredentialForm
//     └── DeviceCredentialCard
// ============================================================


import {
    useEffect,
    useEffectEvent,
    useMemo,
    useState,
} from "react";


import {
    Plus,
    RefreshCw,
    Search,
    ShieldCheck,
} from "lucide-react";


import DeviceCredentialCard
    from "./DeviceCredentialCard";


import DeviceCredentialForm
    from "./DeviceCredentialForm";


import {
    useDeviceCredentials,
} from "../../../hooks/vault/useDeviceCredentials";


import {
    useDeviceCredentialForm,
} from "../../../hooks/vault/useDeviceCredentialForm";


import type {
    DeviceCredential,
} from "../../../types/deviceCredentials";

import { CardGridSkeleton }
    from "../../ui/Skeletons";
import { Button } from "../../ui/Button";
import SearchField from "../../ui/SearchField";
import EmptyState from "../../ui/EmptyState";
import AccessModeBadge from "../../ui/AccessModeBadge";
import PanelHeader from "../../ui/PanelHeader";
import { useInteraction } from "../../../context/useInteraction";
import { t } from "../../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface DeviceCredentialsPanelProps {

    // Mantém mensagens globais coordenadas pela página Vault.
    setError:
        (message: string) => void;

    setSuccessMessage:
        (message: string) => void;

    canCreate: boolean;
    canEdit: boolean;
    canDelete: boolean;

    // Token opcional usado pelo VaultHeader.
    //
    // Sempre que o valor aumenta, o painel abre o formulário
    // de criação. Assim o Header não precisa conhecer detalhes
    // internos do formulário.
    createRequestToken?:
        number;
}


// ============================================================
// COMPONENTE
// ============================================================

function DeviceCredentialsPanel({
    setError,
    setSuccessMessage,
    canCreate,
    canEdit,
    canDelete,
    createRequestToken = 0,
}: DeviceCredentialsPanelProps) {

    const { confirm } = useInteraction();

    // ========================================================
    // CRUD
    // ========================================================

    const {
        credentials,

        loadingCredentials,
        creatingCredential,
        updatingCredentialId,
        deletingCredentialId,

        carregarCredenciais,
        criarCredencial,
        editarCredencial,
        excluirCredencial,
    } = useDeviceCredentials({
        setError,
        setSuccessMessage,
    });


    // ========================================================
    // FORMULÁRIO
    // ========================================================

    const {
        formMode,
        formData,
        editingCredential,

        openCreateForm,
        openEditForm,
        updateField,
        closeForm,
        submitForm,
    } = useDeviceCredentialForm({
        setError,
        setSuccessMessage,
        createCredential:
            criarCredencial,
        updateCredential:
            editarCredencial,
    });


    // ========================================================
    // BUSCA
    // ========================================================

    const [
        searchTerm,
        setSearchTerm,
    ] = useState(
        ""
    );

    const handleCreateRequest = useEffectEvent(
        openCreateForm
    );


    // ========================================================
    // AÇÃO EXTERNA DE CRIAÇÃO
    // ========================================================
    //
    // O VaultHeader poderá solicitar a abertura do formulário
    // incrementando createRequestToken.
    //
    // Token 0 representa "nenhuma solicitação ainda".
    // ========================================================

    useEffect(
        () => {

            if (
                createRequestToken > 0
            ) {

                const openRequest = window.setTimeout(
                    handleCreateRequest,
                    0
                );

                return () => window.clearTimeout(openRequest);
            }

        },
        [
            createRequestToken,
        ]
    );


    // ========================================================
    // FILTRAGEM LOCAL
    // ========================================================
    //
    // Nenhum segredo participa do filtro.
    // ========================================================

    const filteredCredentials =
        useMemo(
            () => {

                const query =
                    searchTerm
                        .trim()
                        .toLocaleLowerCase(
                            "pt-BR"
                        );


                if (
                    !query
                ) {

                    return credentials;
                }


                return credentials.filter(
                    (credential) => {

                        const name =
                            credential.name
                                ?.toLocaleLowerCase(
                                    "pt-BR"
                                ) || "";

                        const domain =
                            credential.domain
                                ?.toLocaleLowerCase(
                                    "pt-BR"
                                ) || "";

                        const username =
                            credential.username
                                ?.toLocaleLowerCase(
                                    "pt-BR"
                                ) || "";

                        const account =
                            `${domain}\\${username}`;


                        return (
                            name.includes(query)
                            ||
                            domain.includes(query)
                            ||
                            username.includes(query)
                            ||
                            account.includes(query)
                        );
                    }
                );
            },
            [
                credentials,
                searchTerm,
            ]
        );


    // ========================================================
    // EXCLUSÃO
    // ========================================================

    const handleDelete =
        async (
            credential: DeviceCredential
        ) => {

            const confirmed = await confirm({
                title: t("Excluir credencial do dispositivo?"),
                description: t("A credencial “{name}” deixará de estar disponível para novas execuções.", { name: credential.name }),
                detail: t("Esta ação não pode ser desfeita."),
                confirmLabel: t("Excluir credencial"),
                tone: "danger",
            });


            if (
                !confirmed
            ) {

                return;
            }


            await excluirCredencial(
                credential.id
            );
        };


    // ========================================================
    // ESTADO DE SALVAMENTO
    // ========================================================

    const savingForm =
        formMode === "create"
            ? creatingCredential
            : (
                editingCredential !== null
                &&
                updatingCredentialId ===
                    editingCredential.id
            );


    // ========================================================
    // INTERFACE
    // ========================================================

    return (

        <section className="device-credentials-panel">

            {/* ==================================================
                CABEÇALHO INTERNO
                ================================================== */}

            <PanelHeader
                icon={<ShieldCheck />}
                title={t("Credenciais de Dispositivo")}
                description={t("Identidades Windows protegidas para execução controlada nos Devices.")}
                actions={canCreate ? (
                    <Button disabled={creatingCredential} onClick={openCreateForm}>
                        <Plus size={16} aria-hidden="true" />
                        {t("Nova credencial")}
                    </Button>
                ) : <AccessModeBadge />}
            />


            {/* ==================================================
                FORMULÁRIO
                ================================================== */}

            {formMode && (

                <DeviceCredentialForm
                    mode={
                        formMode
                    }
                    formData={
                        formData
                    }
                    hasExistingPassword={
                        editingCredential
                            ?.has_password ??
                        false
                    }
                    saving={
                        savingForm
                    }
                    onChange={
                        updateField
                    }
                    onSubmit={
                        submitForm
                    }
                    onCancel={
                        closeForm
                    }
                />

            )}


            {/* ==================================================
                TOOLBAR
                ================================================== */}

            <div className="device-credentials-toolbar">

                <SearchField
                    label={t("Buscar credenciais de dispositivo")}
                    containerClassName="device-credentials-search"
                    value={searchTerm}
                    placeholder={t("Buscar por nome, domínio ou usuário...")}
                    clearLabel={t("Limpar busca de credenciais")}
                    onValueChange={setSearchTerm}
                />


                <Button
                    variant="secondary"
                    size="sm"
                    disabled={
                        loadingCredentials
                    }
                    onClick={
                        () => {
                            void carregarCredenciais();
                        }
                    }
                >

                    <RefreshCw
                        size={15}
                        aria-hidden="true"
                    />

                    {t("Atualizar")}

                </Button>

            </div>


            {/* ==================================================
                CONTEÚDO
                ================================================== */}

            {loadingCredentials ? (
                <CardGridSkeleton count={3} />

            ) : credentials.length === 0 ? (

                <EmptyState
                    fill
                    icon={<ShieldCheck />}
                    title={t("Nenhuma credencial de dispositivo")}
                    description={t("Crie a primeira identidade Windows para utilização controlada pelos dispositivos.")}
                    action={(
                        canCreate ? <Button onClick={openCreateForm}>
                            <Plus size={16} aria-hidden="true" />
                            {t("Criar credencial")}
                        </Button> : undefined
                    )}
                />

            ) : filteredCredentials.length === 0 ? (

                <EmptyState
                    fill
                    icon={<Search />}
                    title={t("Nenhuma credencial encontrada")}
                    description={t("Ajuste o termo informado ou limpe a busca para visualizar todas as credenciais.")}
                    action={<Button size="sm" onClick={() => setSearchTerm("")}>{t("Limpar busca")}</Button>}
                />

            ) : (

                <div className="device-credentials-list">

                    {filteredCredentials.map(
                        (credential) => (

                            <DeviceCredentialCard
                                key={
                                    credential.id
                                }
                                credential={
                                    credential
                                }
                                deleting={
                                    deletingCredentialId ===
                                    credential.id
                                }
                                canEdit={canEdit}
                                canDelete={canDelete}
                                onEdit={
                                    openEditForm
                                }
                                onDelete={
                                    handleDelete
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

export default DeviceCredentialsPanel;
