import { useRef } from "react";

import { useLocation, useNavigate, useParams } from "react-router-dom";

import type {
    StudioLocationState,
} from "../types/robotStudio";

import { useRobotStudioData } from "../hooks/robot-studio/useRobotStudioData";
import { useRobotStudioCheckout } from "../hooks/robot-studio/useRobotStudioCheckout";
import { useRobotStudioWorkspace } from "../hooks/robot-studio/useRobotStudioWorkspace";
import { useRobotStudioEntrypoint } from "../hooks/robot-studio/useRobotStudioEntrypoint";
import { useRobotStudioLibraries } from "../hooks/robot-studio/useRobotStudioLibraries";
import { useRobotStudioLibraryCheckout } from "../hooks/robot-studio/useRobotStudioLibraryCheckout";
import { useRobotStudioWorkspaceAssets } from "../hooks/robot-studio/useRobotStudioWorkspaceAssets";

import StudioTopBar from "../components/robot-studio/layout/StudioTopBar";
import StudioExplorerPanel from "../components/robot-studio/layout/StudioExplorerPanel";
import StudioCenter from "../components/robot-studio/layout/StudioCenter";
import StudioModals from "../components/robot-studio/layout/StudioModals";
import StudioFooter from "../components/robot-studio/layout/StudioFooter";
import { styles } from "../components/robot-studio/layout/robotStudioStyles";
import "./RobotStudio.css";
import { t } from "../i18n/index.ts";
// ============================================================
// SAVANNAZ CORE - ROBOT STUDIO
// ============================================================
//
// Página orquestradora do ambiente de desenvolvimento.
//
// As regras de dados, Checkout, Workspace e Libraries ficam
// isoladas nos hooks especializados. Esta página mantém a
// composição visual já existente do Studio e seus estilos.
// ============================================================

function RobotStudio() {

    const navigate = useNavigate();
    const location = useLocation();

    const { projectId } =
        useParams<{ projectId: string }>();


    // ========================================================
    // DADOS / RBAC
    // ========================================================

    const {
        project,
        permissionsLoaded,
        canViewDevelopment,
        canEditWorkspace,
        canCheckout,
        canForceCheckoutRelease,
        canViewLibraries,
        canUseLibrary,
        canCreateLibrary,
    } = useRobotStudioData({
        projectId,
    });


    // ========================================================
    // CHECKOUT + OUTPUT
    // ========================================================
    //
    // O bloqueio visual do Checkin por dirtyFiles continua na
    // página logo abaixo. Por isso o hook recebe zero aqui e a
    // validação real usa o Set do Workspace antes da chamada.
    // ========================================================

    const checkout =
        useRobotStudioCheckout({
            projectId,
            permissionsLoaded,
            canViewDevelopment,
            canEditWorkspace,
            canCheckout,
            canForceCheckoutRelease,
            dirtyFilesCount: 0,
        });

    const {
        checkoutState,
        loadingCheckout,
        checkoutActionLoading,
        ownsCheckout,
        canWriteWorkspace,
        workspaceReadOnlyMessage,
        carregarCheckout,
        realizarCheckout,
        realizarForceReleaseCheckout,
        showOutput,
        setShowOutput,
        outputLines,
        setOutputLines,
    } = checkout;


    // ========================================================
    // WORKSPACE
    // ========================================================

    const workspaceController =
        useRobotStudioWorkspace({
            projectId,
            permissionsLoaded,
            canViewDevelopment,
            canWriteWorkspace,
            carregarCheckout,
            setOutputLines,
        });

    const {
        workspace,
        setWorkspace,
        activeFileId,
        setActiveFileId,
        activeFile,
        openTabs,
        setOpenTabs,
        expandedFolders,
        setExpandedFolders,
        selectedFolderId,
        setSelectedFolderId,
        dirtyFiles,
        // Permite ao hook de Libraries sincronizar o estado
        // de arquivos modificados quando a composição mudar.
        setDirtyFiles,
        dirty,
        openFile,
        closeTab,
        handleEditorChange,
        saveWorkspace,
        createFile,
        createFolder,
        createFileInFolder,
        createFolderInFolder,
        renomearItem,
        excluirItem,
        toggleFolder,
    } = workspaceController;


    // ========================================================
    // ENTRYPOINT DO PROJETO
    // ========================================================

    const projectEntrypoint = useRobotStudioEntrypoint({
        projectId,
        canWriteWorkspace,
        workspace,
        openFile,
        closeTab,
        setOutputLines,
    });


    // SAVANNAZ_LIBRARY_CHECKOUT_V1:HOOK
    // ========================================================
    // LIBRARY CHECKOUT
    // ========================================================
    //
    // O Checkout da Library é global por library_id, mas é
    // adquirido e liberado somente dentro do projeto aberto.
    // ========================================================

    const libraryCheckout =
        useRobotStudioLibraryCheckout({
            projectId,
            enabled:
                permissionsLoaded &&
                canViewLibraries,
            canWriteWorkspace,
            dirtyFiles,
            setOutputLines,
        });


    // ========================================================
    // WORKSPACE ASSETS / BINÁRIOS
    // ========================================================
    //
    // Upload e download de arquivos não textuais ficam isolados
    // do Monaco e do fluxo de salvar arquivo UTF-8.
    // ========================================================

    const workspaceAssetInputRef = useRef<HTMLInputElement>(null);
    const workspaceAssets =
        useRobotStudioWorkspaceAssets({
            projectId,
            fileInputRef: workspaceAssetInputRef,
            canWritePath:
                libraryCheckout.canWritePath,
            setWorkspace,
            setExpandedFolders,
            setOutputLines,
            carregarCheckout,
        });


    // ========================================================
    // CHECKIN
    // ========================================================
    //
    // Preserva a regra original: não libera o Checkout quando
    // existe qualquer arquivo ainda não salvo.
    // ========================================================

    const realizarCheckin = async () => {

        if (dirtyFiles.size > 0) {
            setOutputLines((current) => [
                ...current,
                t("[SAVANNAZ] CHECKIN BLOQUEADO: salve as alterações antes de liberar o projeto."),
            ]);

            return;
        }

        if (libraryCheckout.hasOwnedCheckouts) {
            setOutputLines((current) => [
                ...current,
                t("[SAVANNAZ] CHECKIN BLOQUEADO: faça Check-in das bibliotecas em edição antes de liberar o projeto."),
            ]);

            return;
        }

        await checkout.realizarCheckin();
    };


    // ========================================================
    // LIBRARIES
    // ========================================================

    const {
        showLibraryActions,
        setShowLibraryActions,
        showAddExistingLibraries,
        setShowAddExistingLibraries,
        availableLibraries,
        selectedExistingLibraries,
        selectedExistingVersions,
        loadingAvailableLibraries,
        addingExistingLibraries,
        existingLibraryError,
        showCreateLibrary,
        setShowCreateLibrary,
        libraryName,
        setLibraryName,
        libraryImportName,
        setLibraryImportName,
        libraryImportTouched,
        setLibraryImportTouched,
        libraryDescription,
        setLibraryDescription,
        libraryCreateError,
        setLibraryCreateError,
        creatingLibrary,

        showImportLibrary,
        setShowImportLibrary,

        importingLibrary,
        importLibraryError,
        setImportLibraryError,

        suggestImportName,
        abrirGerenciamentoBibliotecas,
        abrirCriacaoBiblioteca,
        criarBibliotecaProjeto,

        abrirImportacaoBiblioteca,
        importarBibliotecaProjeto,

        abrirBibliotecasExistentes,
        alternarBibliotecaExistente,
        selecionarVersaoBibliotecaExistente,
        adicionarBibliotecasExistentes,
        removerBibliotecaDoProjeto,
        } = useRobotStudioLibraries({
        projectId,
        canWriteWorkspace,
        canViewLibraries,
        canUseLibrary,
        canCreateLibrary,

        // Estado dos arquivos modificados do Workspace.
        // O hook de Libraries recebe tanto o estado atual quanto
        // o setter para manter a composição do projeto sincronizada.
        dirtyFiles,
        setDirtyFiles,

        setWorkspace,
        setOpenTabs,
        setActiveFileId,
        setSelectedFolderId,
        setExpandedFolders,
        openFile,
        carregarCheckout,
        setOutputLines,
    });


    // ========================================================
    // NOME VISUAL DO PROJETO
    // ========================================================

    const projectName =
        project?.name ||
        (
            location.state as StudioLocationState | null
        )?.projectName ||
        t("Projeto {projectId}", { projectId: projectId || "" });

    const canWriteActiveFile =
        activeFile?.type === "file"
            ? libraryCheckout.canWritePath(activeFile.id)
            : false;

    const canWriteSelectedFolder =
        selectedFolderId
            ? libraryCheckout.canWritePath(selectedFolderId)
            : canWriteWorkspace;

    const activeReadOnlyMessage =
        libraryCheckout.readOnlyMessageForPath(
            activeFile?.id,
            workspaceReadOnlyMessage
        );


    // ========================================================
    // INTERFACE
    // ========================================================

    if (!permissionsLoaded) {
        return (
            <div
                className="robot-studio"
                style={{
                    ...styles.page,
                    alignItems: "center",
                    justifyContent: "center",
                }}
            >
                {t("Verificando permissões...")}
            </div>
        );
    }


    if (!canViewDevelopment) {
        return (
            <div
                className="robot-studio"
                style={{
                    ...styles.page,
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 12,
                }}
            >
                <strong>{t("Acesso não autorizado.")}</strong>

                <span>
                    {t("Seu usuário não possui Development:view.")}
                </span>

                <button
                    type="button"
                    onClick={() => navigate("/")}
                    style={styles.secondaryAccessButton}
                >
                    {t("Voltar")}
                </button>
            </div>
        );
    }


    return (
        <div className="robot-studio route-transition" style={styles.page}>
            <input
                ref={workspaceAssetInputRef}
                type="file"
                hidden
                onChange={workspaceAssets.handleUploadSelected}
            />
            <StudioTopBar
                projectName={projectName}
                projectEntrypoint={projectEntrypoint}
                canWriteWorkspace={canWriteWorkspace}
                loadingCheckout={loadingCheckout}
                ownsCheckout={ownsCheckout}
                checkoutState={checkoutState}
                canCheckout={canCheckout}
                realizarCheckout={realizarCheckout}
                checkoutActionLoading={checkoutActionLoading}
                realizarCheckin={realizarCheckin}
                dirty={dirty}
                canForceCheckoutRelease={canForceCheckoutRelease}
                realizarForceReleaseCheckout={realizarForceReleaseCheckout}
                saveWorkspace={saveWorkspace}
                canWriteActiveFile={canWriteActiveFile}
                activeFile={activeFile}
            />

            {/* =================================================
                WORKSPACE
            ================================================= */}
            <div className="robot-studio__workspace" style={styles.workspace}>
                <StudioExplorerPanel
                    projectName={projectName}
                    workspace={workspace}
                    activeFileId={activeFileId}
                    expandedFolders={expandedFolders}
                    selectedFolderId={selectedFolderId}
                    setSelectedFolderId={setSelectedFolderId}
                    openFile={openFile}
                    createFile={createFile}
                    createFolder={createFolder}
                    createFileInFolder={createFileInFolder}
                    createFolderInFolder={createFolderInFolder}
                    renomearItem={renomearItem}
                    excluirItem={excluirItem}
                    toggleFolder={toggleFolder}
                    canWriteWorkspace={canWriteWorkspace}
                    workspaceReadOnlyMessage={workspaceReadOnlyMessage}
                    libraryCheckout={libraryCheckout}
                    workspaceAssets={workspaceAssets}
                    abrirGerenciamentoBibliotecas={abrirGerenciamentoBibliotecas}
                    removerBibliotecaDoProjeto={removerBibliotecaDoProjeto}
                    canViewLibraries={canViewLibraries}
                    canUseLibrary={canUseLibrary}
                    canCreateLibrary={canCreateLibrary}
                    canWriteSelectedFolder={canWriteSelectedFolder}
                />

                <StudioCenter
                    projectId={projectId}
                    openTabs={openTabs}
                    activeFileId={activeFileId}
                    setActiveFileId={setActiveFileId}
                    activeFile={activeFile}
                    dirtyFiles={dirtyFiles}
                    closeTab={closeTab}
                    handleEditorChange={handleEditorChange}
                    canWriteWorkspace={canWriteWorkspace}
                    showOutput={showOutput}
                    setShowOutput={setShowOutput}
                    outputLines={outputLines}
                    libraryCheckout={libraryCheckout}
                    canWriteActiveFile={canWriteActiveFile}
                    activeReadOnlyMessage={activeReadOnlyMessage}
                />
            </div>

            <StudioModals
                showLibraryActions={showLibraryActions}
                setShowLibraryActions={setShowLibraryActions}
                showAddExistingLibraries={showAddExistingLibraries}
                setShowAddExistingLibraries={setShowAddExistingLibraries}
                availableLibraries={availableLibraries}
                selectedExistingLibraries={selectedExistingLibraries}
                selectedExistingVersions={selectedExistingVersions}
                loadingAvailableLibraries={loadingAvailableLibraries}
                addingExistingLibraries={addingExistingLibraries}
                existingLibraryError={existingLibraryError}
                showCreateLibrary={showCreateLibrary}
                setShowCreateLibrary={setShowCreateLibrary}
                libraryName={libraryName}
                setLibraryName={setLibraryName}
                libraryImportName={libraryImportName}
                setLibraryImportName={setLibraryImportName}
                libraryImportTouched={libraryImportTouched}
                setLibraryImportTouched={setLibraryImportTouched}
                libraryDescription={libraryDescription}
                setLibraryDescription={setLibraryDescription}
                libraryCreateError={libraryCreateError}
                setLibraryCreateError={setLibraryCreateError}
                creatingLibrary={creatingLibrary}
                showImportLibrary={showImportLibrary}
                setShowImportLibrary={setShowImportLibrary}
                importingLibrary={importingLibrary}
                importLibraryError={importLibraryError}
                setImportLibraryError={setImportLibraryError}
                suggestImportName={suggestImportName}
                abrirCriacaoBiblioteca={abrirCriacaoBiblioteca}
                criarBibliotecaProjeto={criarBibliotecaProjeto}
                abrirImportacaoBiblioteca={abrirImportacaoBiblioteca}
                importarBibliotecaProjeto={importarBibliotecaProjeto}
                abrirBibliotecasExistentes={abrirBibliotecasExistentes}
                alternarBibliotecaExistente={alternarBibliotecaExistente}
                selecionarVersaoBibliotecaExistente={selecionarVersaoBibliotecaExistente}
                adicionarBibliotecasExistentes={adicionarBibliotecasExistentes}
                canCreateLibrary={canCreateLibrary}
                canViewLibraries={canViewLibraries}
                canUseLibrary={canUseLibrary}
            />

            <StudioFooter
                projectId={projectId}
                activeFile={activeFile}
            />
        </div>
    );
}

export default RobotStudio;
