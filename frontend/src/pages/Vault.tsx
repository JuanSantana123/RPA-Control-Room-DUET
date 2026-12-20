// ============================================================
// SAVANNAZ CORE - VAULT PAGE
// ============================================================
//
// Página principal do Credential Vault.
//
// Responsabilidade:
// - compor a interface do Vault;
// - coordenar os hooks especializados;
// - conectar a árvore de pastas às credenciais;
// - apresentar mensagens globais;
// - encaminhar as ações para os componentes visuais.
//
// Arquitetura:
//
// Vault
//   │
//   ├── useVaultFolders
//   │     ├── árvore de pastas
//   │     ├── seleção
//   │     ├── criação
//   │     └── exclusão
//   │
//   ├── useVaultCredentials
//   │     ├── carregamento
//   │     └── exclusão
//   │
//   ├── useVaultCredentialCreation
//   │     ├── formulário
//   │     ├── campos dinâmicos
//   │     └── criação
//   │
//   ├── useVaultCredentialEditing
//   │     ├── edição de campos
//   │     ├── proteção de segredos
//   │     └── atualização
//   │
//   ├── VaultHeader
//   ├── VaultFolderCreatePanel
//   ├── VaultFoldersPanel
//   └── VaultCredentialsPanel
//
// REGRA CRÍTICA:
// A página não manipula valores secretos. A semântica
// keep_existing permanece isolada no hook de edição.
//
// Esta página NÃO:
// - executa chamadas HTTP diretamente;
// - implementa CRUD;
// - percorre árvores recursivamente;
// - manipula campos de credenciais diretamente.
//
// Ela funciona como camada de composição.
// ============================================================

import {
    useState,
} from "react";
import { LockKeyhole } from "lucide-react";
import { useAuth } from "../context/useAuth";

import VaultHeader
    from "../components/vault/VaultHeader";

import VaultFolderCreatePanel
    from "../components/vault/VaultFolderCreatePanel";

import VaultFoldersPanel
    from "../components/vault/VaultFoldersPanel";

import VaultCredentialsPanel
    from "../components/vault/VaultCredentialsPanel";

import VaultCredentialTabs, {
    type VaultCredentialSection,
} from "../components/vault/VaultCredentialTabs";
// ============================================================
// CREDENCIAIS DE DISPOSITIVO
// ============================================================
//
// Painel operacional separado do fluxo de Automação.
//
// O Vault continua responsável apenas por composição.
// CRUD, formulário e HTTP permanecem nos módulos específicos.
// ============================================================

import DeviceCredentialsPanel
    from "../components/vault/device/DeviceCredentialsPanel";
import {
    useVaultFolders,
} from "../hooks/vault/useVaultFolders";

import {
    useVaultCredentials,
} from "../hooks/vault/useVaultCredentials";

import {
    useVaultCredentialCreation,
} from "../hooks/vault/useVaultCredentialCreation";

import {
    useVaultCredentialEditing,
} from "../hooks/vault/useVaultCredentialEditing";

import type {
    VaultFolder,
} from "../types/vault";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import { t } from "../i18n/index.ts";


// ============================================================
// PÁGINA VAULT
// ============================================================

function Vault() {

    const { can } = useAuth();
    const canViewDeviceCredentials = can("DeviceCredentials:view");
    const canCreateVault = can("Vault:create");
    const canEditVault = can("Vault:edit");
    const canDeleteVault = can("Vault:delete");
    const canCreateDeviceCredentials = can("DeviceCredentials:create");
    const canEditDeviceCredentials = can("DeviceCredentials:edit");
    const canDeleteDeviceCredentials = can("DeviceCredentials:delete");

    // ========================================================
    // MENSAGENS GLOBAIS
    // ========================================================
    //
    // Permanecem na página porque são compartilhadas entre
    // operações de pastas e credenciais.
    // ========================================================

    const [
        error,
        setError,
    ] = useState("");


    const [
        successMessage,
        setSuccessMessage,
    ] = useState("");


    // ========================================================
    // SEÇÃO ATIVA DO VAULT
    // ========================================================
    //
    // A página continua sendo apenas a camada de composição.
    //
    // "automation":
    //     fluxo atual de pastas + credenciais.
    //
    // "device":
    //     fluxo separado de identidades Windows.
    //
    // Nenhum segredo é manipulado neste estado.
    // ========================================================

    const [
        activeSection,
        setActiveSection,
    ] = useState<VaultCredentialSection>(
        "automation"
    );


    // ========================================================
    // CREDENCIAIS
    // ========================================================
    //
    // Primeiro inicializamos a camada responsável pela lista
    // de credenciais, pois suas funções de reload são utilizadas
    // pelos hooks de criação e edição.
    // ========================================================

    const {
        credentials,
        loadingCredentials,
        refreshingCredentials,
        lastUpdatedAt,

        carregarCredenciais,
        limparCredenciais,
        excluirCredencial,
    } = useVaultCredentials({
        setError,
        setSuccessMessage,
    });


    // ========================================================
    // CRIAÇÃO DE CREDENCIAL
    // ========================================================

    const {
        showNewCredentialForm,

        newCredentialName,
        setNewCredentialName,

        newCredentialFields,
        creatingCredential,

        abrirNovaCredencial,
        fecharNovaCredencial,

        adicionarCampo,
        removerCampo,
        atualizarCampo,

        cancelarNovaCredencial,
        criarCredencial,
    } = useVaultCredentialCreation({
        setError,
        setSuccessMessage,

        reloadCredentials:
            carregarCredenciais,
    });


    // ========================================================
    // EDIÇÃO DE CREDENCIAL
    // ========================================================

    const {
        editingCredential,
        editCredentialFields,
        updatingCredential,

        iniciarEdicaoCredencial,
        atualizarCampoEdicao,
        adicionarCampoEdicao,
        removerCampoEdicao,
        cancelarEdicaoCredencial,
        salvarEdicaoCredencial,
    } = useVaultCredentialEditing({
        setError,
        setSuccessMessage,

        reloadCredentials:
            carregarCredenciais,

        closeCreationForm:
            fecharNovaCredencial,
    });


    // ========================================================
    // CALLBACK - SELEÇÃO DE PASTA
    // ========================================================
    //
    // Preserva o fluxo existente:
    //
    // 1. fecha o formulário de nova credencial;
    // 2. carrega as credenciais da pasta escolhida.
    //
    // A própria seleção da pasta continua pertencendo ao
    // useVaultFolders.
    // ========================================================

    const handleFolderSelected =
        (
            folder: VaultFolder
        ) => {

            fecharNovaCredencial();

            carregarCredenciais(
                folder.id
            );
        };


    // ========================================================
    // CALLBACK - PASTA SELECIONADA EXCLUÍDA
    // ========================================================
    //
    // O Vault original limpa as credenciais exibidas quando
    // a pasta atualmente selecionada é excluída.
    // ========================================================

    const handleSelectedFolderDeleted =
        () => {

            limparCredenciais();
        };


    // ========================================================
    // PASTAS
    // ========================================================

    const {
        folders,
        selectedFolder,
        loadingFolders,

        showNewFolderForm,

        newFolderName,
        setNewFolderName,

        newFolderParentId,
        setNewFolderParentId,

        creatingFolder,

        abrirNovaPasta,
        abrirNovaSubpasta,
        cancelarNovaPasta,

        criarPasta,
        selecionarPasta,
        excluirPasta,
    } = useVaultFolders({
        setError,
        setSuccessMessage,

        onFolderSelected:
            handleFolderSelected,

        onSelectedFolderDeleted:
            handleSelectedFolderDeleted,
    });


    // ========================================================
    // CALLBACK - TROCA DE SEÇÃO
    // ========================================================
    //
    // Ao sair do contexto de Automação:
    //
    // - fecha criação de pasta;
    // - fecha criação de credencial;
    // - fecha eventual edição de credencial;
    // - limpa mensagens transitórias.
    //
    // Não removemos a pasta selecionada nem descarregamos os
    // dados atuais. Assim, ao retornar para Automação, o estado
    // de navegação continua preservado.
    // ========================================================

    const handleCredentialSectionChange =
        (
            section: VaultCredentialSection
        ) => {

            if (
                section === activeSection
            ) {
                return;
            }


            setError("");
            setSuccessMessage("");


            if (
                section === "device"
            ) {

                cancelarNovaPasta();
                fecharNovaCredencial();
                cancelarEdicaoCredencial();
            }


            setActiveSection(
                section
            );
        };


    // ========================================================
    // CALLBACK - AÇÃO DO CABEÇALHO
    // ========================================================
    //
    // O VaultHeader atual possui a ação "Nova pasta".
    //
    // Como pastas pertencem exclusivamente às credenciais de
    // Automação, caso a ação seja utilizada enquanto a aba de
    // Device estiver selecionada, retornamos primeiro para a
    // seção correta e só então abrimos o formulário.
    //
    // Dessa forma não alteramos a responsabilidade do Header
    // nesta etapa e também não criamos pasta dentro de Device.
    // ========================================================

    const handleHeaderNewFolder =
        () => {

            if (
                activeSection !== "automation"
            ) {

                setActiveSection(
                    "automation"
                );
            }


            abrirNovaPasta();
        };


    // ========================================================
    // CRIAR CREDENCIAL
    // ========================================================
    //
    // O hook recebe a pasta selecionada no momento da ação,
    // preservando o folder_id utilizado pelo Vault original.
    // ========================================================

    const handleCreateCredential =
        async () => {

            await criarCredencial(
                selectedFolder
            );
        };


    // ========================================================
    // SALVAR EDIÇÃO
    // ========================================================

    const handleSaveCredentialEdit =
        async () => {

            await salvarEdicaoCredencial(
                selectedFolder?.id ??
                null
            );
        };


    // ========================================================
    // EXCLUIR CREDENCIAL
    // ========================================================

    const handleDeleteCredential =
        async (
            credential:
                Parameters<
                    typeof excluirCredencial
                >[0]
        ) => {

            await excluirCredencial(
                credential,
                selectedFolder?.id ??
                null
            );
        };


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div className="page-container vault-page">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <VaultHeader
                canCreateFolders={canCreateVault}
                onNewFolder={
                    handleHeaderNewFolder
                }
            />


            {/* ==================================================
                NAVEGAÇÃO ENTRE TIPOS DE CREDENCIAL
                ================================================== */}

            <VaultCredentialTabs
                activeSection={
                    activeSection
                }
                onChange={
                    handleCredentialSectionChange
                }
            />


            {/* ==================================================
                NOVA PASTA
                ================================================== */}

            {(
                activeSection === "automation"
                &&
                showNewFolderForm
            ) && (

                <VaultFolderCreatePanel
                    folders={
                        folders
                    }
                    newFolderName={
                        newFolderName
                    }
                    setNewFolderName={
                        setNewFolderName
                    }
                    newFolderParentId={
                        newFolderParentId
                    }
                    setNewFolderParentId={
                        setNewFolderParentId
                    }
                    creatingFolder={
                        creatingFolder
                    }
                    onCreate={
                        criarPasta
                    }
                    onCancel={
                        cancelarNovaPasta
                    }
                />

            )}


            {/* ==================================================
                ERRO
                ================================================== */}

            {error && (

                <FeedbackBanner
                    tone="error"
                    title={t("Não foi possível concluir a operação")}
                    message={error}
                    hint={t("Nenhum segredo é removido ou alterado quando uma consulta falha.")}
                    onDismiss={() => setError("")}
                />

            )}


            {/* ==================================================
                SUCESSO
                ================================================== */}

            {successMessage && (

                <FeedbackBanner
                    tone="success"
                    title={t("Operação concluída")}
                    message={successMessage}
                    onDismiss={() => setSuccessMessage("")}
                />

            )}


            {/* ==================================================
                CONTEÚDO
                ================================================== */}

            {activeSection === "automation" ? (

                <div
                    id="vault-panel-automation"
                    role="tabpanel"
                    aria-labelledby="vault-tab-automation"
                >

                    <div className="vault-layout">

                {/* ==================================================
                    ÁRVORE DE PASTAS
                    ================================================== */}

                <VaultFoldersPanel
                    folders={
                        folders
                    }
                    selectedFolder={
                        selectedFolder
                    }
                    loading={
                        loadingFolders
                    }
                    canCreate={canCreateVault}
                    canDelete={canDeleteVault}
                    onSelect={
                        selecionarPasta
                    }
                    onNewSubfolder={
                        abrirNovaSubpasta
                    }
                    onDelete={
                        excluirPasta
                    }
                />


                {/* ==================================================
                    CREDENCIAIS
                    ================================================== */}

                <VaultCredentialsPanel
                    selectedFolder={
                        selectedFolder
                    }
                    credentials={
                        credentials
                    }
                    loadingCredentials={
                        loadingCredentials
                    }
                    refreshingCredentials={refreshingCredentials}
                    lastUpdatedAt={lastUpdatedAt}
                    onRefresh={() => selectedFolder
                        ? carregarCredenciais(selectedFolder.id)
                        : Promise.resolve()}
                    canCreate={canCreateVault}
                    canEdit={canEditVault}
                    canDelete={canDeleteVault}

                    // ----------------------------------------------
                    // CRIAÇÃO
                    // ----------------------------------------------

                    showNewCredentialForm={
                        showNewCredentialForm
                    }
                    newCredentialName={
                        newCredentialName
                    }
                    setNewCredentialName={
                        setNewCredentialName
                    }
                    newCredentialFields={
                        newCredentialFields
                    }
                    creatingCredential={
                        creatingCredential
                    }
                    onOpenCreate={
                        abrirNovaCredencial
                    }
                    onUpdateCreateField={
                        atualizarCampo
                    }
                    onAddCreateField={
                        adicionarCampo
                    }
                    onRemoveCreateField={
                        removerCampo
                    }
                    onSaveCreate={
                        handleCreateCredential
                    }
                    onCancelCreate={
                        cancelarNovaCredencial
                    }

                    // ----------------------------------------------
                    // EDIÇÃO
                    // ----------------------------------------------

                    editingCredential={
                        editingCredential
                    }
                    editCredentialFields={
                        editCredentialFields
                    }
                    updatingCredential={
                        updatingCredential
                    }
                    onEdit={
                        iniciarEdicaoCredencial
                    }
                    onUpdateEditField={
                        atualizarCampoEdicao
                    }
                    onAddEditField={
                        adicionarCampoEdicao
                    }
                    onRemoveEditField={
                        removerCampoEdicao
                    }
                    onSaveEdit={
                        handleSaveCredentialEdit
                    }
                    onCancelEdit={
                        cancelarEdicaoCredencial
                    }

                    // ----------------------------------------------
                    // EXCLUSÃO
                    // ----------------------------------------------

                    onDelete={
                        handleDeleteCredential
                    }
                />

                    </div>

                </div>

            ) : (

                <div
                    id="vault-panel-device"
                    role="tabpanel"
                    aria-labelledby="vault-tab-device"
                    className="vault-credentials-panel"
                >

                    {/* ==================================================
                        CREDENCIAIS DE DISPOSITIVO
                        ==================================================

                        Toda a lógica operacional permanece isolada no
                        módulo Device Credentials.

                        Esta página fornece apenas os setters das mensagens
                        globais compartilhadas pelo Vault.
                        ================================================== */}

                    {canViewDeviceCredentials ? (
                        <DeviceCredentialsPanel
                            setError={setError}
                            setSuccessMessage={setSuccessMessage}
                            canCreate={canCreateDeviceCredentials}
                            canEdit={canEditDeviceCredentials}
                            canDelete={canDeleteDeviceCredentials}
                        />
                    ) : (
                        <section className="device-credentials-panel device-credentials-access-state">
                            <div className="device-credentials-state" role="status">
                                <LockKeyhole size={26} strokeWidth={1.7} aria-hidden="true" />
                                <strong>{t("Acesso restrito")}</strong>
                                <span>
                                    {t("Seu perfil não possui permissão para consultar credenciais de dispositivo. Solicite a permissão DeviceCredentials:view a um administrador.")}
                                </span>
                            </div>
                        </section>
                    )}

                </div>

            )}

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default Vault;
