import ProjectCheckoutHistoryModal
from "../projects/ProjectCheckoutHistoryModal";

// Painel lateral responsável pela visualização e edição dos
// detalhes de planejamento e comentários do card do Kanban.
//
// O componente permanece exclusivamente visual.
//
// Estados, carregamento e persistência dos detalhes pertencem
// ao hook useDevelopmentCardDetails. Development.tsx apenas
// conecta o painel ao restante da página.
import CardDetailsPanel
    from "../kanban/CardDetailsPanel";

// Modal responsável exclusivamente pela interface de execução
// de um AutomationProject em um Agent.
//
// Carregamento dos Agents, seleção e execução pertencem
// ao hook useDevelopmentExecution.
//
// Development.tsx apenas conecta o modal às permissões
// e aos demais elementos da página.
import ExecutionModal
    from "../modals/ExecutionModal";

// Modal responsável pela interface completa de Release.
//
// Preview, configuração e publicação do Release pertencem
// ao hook useDevelopmentRelease.
//
// Development.tsx conecta o resultado à lista de projetos,
// ao Kanban e ao feedback geral da página.
import PublishModal
    from "../modals/PublishModal";

// Modal visual do fluxo de importação de projeto Python.
import ProjectImportDialog
    from "../import/ProjectImportDialog";

// Menu flutuante responsável pelas ações disponíveis
// sobre um projeto da lista de Desenvolvimento.
// O posicionamento e a abertura do menu permanecem como
// estado visual do Development.tsx.
//
// A operação de soft delete pertence ao hook
// useDevelopmentProjectActions.
import ProjectOptionsMenu
    from "../projects/ProjectOptionsMenu";

import type { Dispatch, SetStateAction } from "react";
import type {
    ProjectMenuState,
} from "../../../types/development";
import type {
    CardDetailsController,
    CheckoutHistoryController,
    DataController,
    ExecutionController,
    ImportController,
    ProjectActionsController,
    ReleaseController,
} from "./developmentControllers";

interface DevelopmentModalsProps {
    projects: DataController["projects"];
    executingProjectId: ExecutionController["executingProjectId"];
    projectToExecute: ExecutionController["projectToExecute"];
    executionAgents: ExecutionController["executionAgents"];
    selectedExecutionAgentId: ExecutionController["selectedExecutionAgentId"];
    loadingExecutionAgents: ExecutionController["loadingExecutionAgents"];
    executionError: ExecutionController["executionError"];
    changeExecutionAgent: ExecutionController["changeExecutionAgent"];
    closeExecutionModal: ExecutionController["closeExecutionModal"];
    executeDevelopmentProject: ExecutionController["executeDevelopmentProject"];
    checkoutHistoryProject: CheckoutHistoryController["checkoutHistoryProject"];
    checkoutHistoryEvents: CheckoutHistoryController["checkoutHistoryEvents"];
    loadingCheckoutHistory: CheckoutHistoryController["loadingCheckoutHistory"];
    checkoutHistoryError: CheckoutHistoryController["checkoutHistoryError"];
    closeCheckoutHistory: CheckoutHistoryController["closeCheckoutHistory"];
    deletingProjectId: ProjectActionsController["deletingProjectId"];
    deleteProject: ProjectActionsController["deleteProject"];
    importDialogOpen: ImportController["importDialogOpen"];
    selectedImportFile: ImportController["selectedImportFile"];
    importAnalysis: ImportController["importAnalysis"];
    importProjectName: ImportController["importProjectName"];
    importProjectDescription: ImportController["importProjectDescription"];
    importEntrypointPath: ImportController["importEntrypointPath"];
    analyzingImport: ImportController["analyzingImport"];
    confirmingImport: ImportController["confirmingImport"];
    importError: ImportController["importError"];
    closeImportDialog: ImportController["closeImportDialog"];
    changeImportFile: ImportController["changeImportFile"];
    setImportProjectName: ImportController["setImportProjectName"];
    setImportProjectDescription: ImportController["setImportProjectDescription"];
    setImportEntrypointPath: ImportController["setImportEntrypointPath"];
    analyzeImport: ImportController["analyzeImport"];
    confirmImport: ImportController["confirmImport"];
    selectedCardProject: CardDetailsController["selectedCardProject"];
    cardUsers: CardDetailsController["cardUsers"];
    cardComments: CardDetailsController["cardComments"];
    cardFunctionalResponsibleId: CardDetailsController["cardFunctionalResponsibleId"];
    cardTechnicalResponsibleId: CardDetailsController["cardTechnicalResponsibleId"];
    cardStartDate: CardDetailsController["cardStartDate"];
    cardDueDate: CardDetailsController["cardDueDate"];
    cardEffortHours: CardDetailsController["cardEffortHours"];
    newCardComment: CardDetailsController["newCardComment"];
    pendingCommentAttachments: CardDetailsController["pendingCommentAttachments"];
    loadingCardDetails: CardDetailsController["loadingCardDetails"];
    savingCardDetails: CardDetailsController["savingCardDetails"];
    addingCardComment: CardDetailsController["addingCardComment"];
    uploadingCommentAttachment: CardDetailsController["uploadingCommentAttachment"];
    cardDetailsError: CardDetailsController["cardDetailsError"];
    setCardFunctionalResponsibleId: CardDetailsController["setCardFunctionalResponsibleId"];
    setCardTechnicalResponsibleId: CardDetailsController["setCardTechnicalResponsibleId"];
    setCardStartDate: CardDetailsController["setCardStartDate"];
    setCardDueDate: CardDetailsController["setCardDueDate"];
    setCardEffortHours: CardDetailsController["setCardEffortHours"];
    setNewCardComment: CardDetailsController["setNewCardComment"];
    closeCardDetails: CardDetailsController["closeCardDetails"];
    saveCardDetails: CardDetailsController["saveCardDetails"];
    addCardComment: CardDetailsController["addCardComment"];
    uploadCommentAttachment: CardDetailsController["uploadCommentAttachment"];
    removeCommentAttachment: CardDetailsController["removeCommentAttachment"];
    projectToPublish: ReleaseController["projectToPublish"];
    publishConfirmation: ReleaseController["publishConfirmation"];
    publishingProjectId: ReleaseController["publishingProjectId"];
    publishError: ReleaseController["publishError"];
    releasePreview: ReleaseController["releasePreview"];
    loadingRelease: ReleaseController["loadingRelease"];
    releaseFolderId: ReleaseController["releaseFolderId"];
    newReleaseFolder: ReleaseController["newReleaseFolder"];
    releaseRobotName: ReleaseController["releaseRobotName"];
    releaseLibraryVersions: ReleaseController["releaseLibraryVersions"];
    newReleaseLibraries: ReleaseController["newReleaseLibraries"];
    setPublishConfirmation: ReleaseController["setPublishConfirmation"];
    setReleaseFolderId: ReleaseController["setReleaseFolderId"];
    setNewReleaseFolder: ReleaseController["setNewReleaseFolder"];
    setReleaseRobotName: ReleaseController["setReleaseRobotName"];
    changeLibraryVersion: ReleaseController["changeLibraryVersion"];
    toggleNewLibrary: ReleaseController["toggleNewLibrary"];
    changeNewLibraryName: ReleaseController["changeNewLibraryName"];
    changeNewLibraryVersion: ReleaseController["changeNewLibraryVersion"];
    closePublishConfirmation: ReleaseController["closePublishConfirmation"];
    publishProject: ReleaseController["publishProject"];
    projectMenu: ProjectMenuState | null;
    setProjectMenu: Dispatch<SetStateAction<ProjectMenuState | null>>;
    canCreateDevelopment: boolean;
    canDeleteDevelopment: boolean;
    canExecuteDevelopment: boolean;
    canPublishDevelopment: boolean;
    canEditDevelopment: boolean;
}

function DevelopmentModals({
    projects,
    executingProjectId,
    projectToExecute,
    executionAgents,
    selectedExecutionAgentId,
    loadingExecutionAgents,
    executionError,
    changeExecutionAgent,
    closeExecutionModal,
    executeDevelopmentProject,
    checkoutHistoryProject,
    checkoutHistoryEvents,
    loadingCheckoutHistory,
    checkoutHistoryError,
    closeCheckoutHistory,
    deletingProjectId,
    deleteProject,
    importDialogOpen,
    selectedImportFile,
    importAnalysis,
    importProjectName,
    importProjectDescription,
    importEntrypointPath,
    analyzingImport,
    confirmingImport,
    importError,
    closeImportDialog,
    changeImportFile,
    setImportProjectName,
    setImportProjectDescription,
    setImportEntrypointPath,
    analyzeImport,
    confirmImport,
    selectedCardProject,
    cardUsers,
    cardComments,
    cardFunctionalResponsibleId,
    cardTechnicalResponsibleId,
    cardStartDate,
    cardDueDate,
    cardEffortHours,
    newCardComment,
    pendingCommentAttachments,
    loadingCardDetails,
    savingCardDetails,
    addingCardComment,
    uploadingCommentAttachment,
    cardDetailsError,
    setCardFunctionalResponsibleId,
    setCardTechnicalResponsibleId,
    setCardStartDate,
    setCardDueDate,
    setCardEffortHours,
    setNewCardComment,
    closeCardDetails,
    saveCardDetails,
    addCardComment,
    uploadCommentAttachment,
    removeCommentAttachment,
    projectToPublish,
    publishConfirmation,
    publishingProjectId,
    publishError,
    releasePreview,
    loadingRelease,
    releaseFolderId,
    newReleaseFolder,
    releaseRobotName,
    releaseLibraryVersions,
    newReleaseLibraries,
    setPublishConfirmation,
    setReleaseFolderId,
    setNewReleaseFolder,
    setReleaseRobotName,
    changeLibraryVersion,
    toggleNewLibrary,
    changeNewLibraryName,
    changeNewLibraryVersion,
    closePublishConfirmation,
    publishProject,
    projectMenu,
    setProjectMenu,
    canCreateDevelopment,
    canDeleteDevelopment,
    canExecuteDevelopment,
    canPublishDevelopment,
    canEditDevelopment,
}: DevelopmentModalsProps) {

    return (
        <>
            {/* =========================================================
                MENU DE OPÇÕES DO PROJETO
            ========================================================= */}

            <ProjectOptionsMenu

                // Estado atual do menu:
                // projectId + posição top/left.
                menu={
                    projectMenu
                }


                // Permissão efetiva para exclusão.
                canDelete={
                    canDeleteDevelopment
                }


                // Projeto que está sendo excluído neste momento.
                deletingProjectId={
                    deletingProjectId
                }


                // Fecha o menu.
                onClose={() => {

                    setProjectMenu(
                        null
                    );
                }}


                // O componente visual devolve somente o ID.
                //
                // Development.tsx continua responsável por localizar
                // o projeto completo e executar deleteProject().
                onDelete={(projectId) => {

                    const project =
                        projects.find(
                            (item) =>
                                item.id ===
                                projectId
                        );


                    if (!project) {
                        return;
                    }


                    void deleteProject(
                        project
                    );
                }}
            />


            {/* =========================================================
                PAINEL LATERAL - DETALHES DO CARD
            ========================================================= */}

            {/*
                    O conteúdo visual pertence ao CardDetailsPanel.

                    Estados, carregamento e persistência pertencem ao
                    useDevelopmentCardDetails. A página apenas conecta
                    o painel ao Kanban.
            */}
            <CardDetailsPanel

                // Projeto atualmente selecionado.
                project={
                    selectedCardProject
                }

                // Dados carregados para o painel.
                users={
                    cardUsers
                }

                comments={
                    cardComments
                }


                // Planejamento.
                functionalResponsibleId={
                    cardFunctionalResponsibleId
                }

                technicalResponsibleId={
                    cardTechnicalResponsibleId
                }

                startDate={
                    cardStartDate
                }

                dueDate={
                    cardDueDate
                }

                effortHours={
                    cardEffortHours
                }


                // Novo comentário.
                newComment={
                    newCardComment
                }

                pendingCommentAttachments={pendingCommentAttachments}


                // Estados operacionais.
                loading={
                    loadingCardDetails
                }

                saving={
                    savingCardDetails
                }

                addingComment={
                    addingCardComment
                }

                uploadingCommentAttachment={uploadingCommentAttachment}

                error={
                    cardDetailsError
                }

                canEdit={
                    canEditDevelopment
                }


                // Atualização dos campos.
                onFunctionalResponsibleChange={
                    setCardFunctionalResponsibleId
                }

                onTechnicalResponsibleChange={
                    setCardTechnicalResponsibleId
                }

                onStartDateChange={
                    setCardStartDate
                }

                onDueDateChange={
                    setCardDueDate
                }

                onEffortHoursChange={
                    setCardEffortHours
                }

                onNewCommentChange={
                    setNewCardComment
                }


                // Ações executadas pelo Development.tsx.
                onClose={
                    closeCardDetails
                }

                onSave={
                    saveCardDetails
                }

                onAddComment={
                    addCardComment
                }

                onUploadCommentAttachment={uploadCommentAttachment}

                onRemoveCommentAttachment={removeCommentAttachment}
            />
            {/* =========================================================
                MODAL - IMPORTAR PROJETO PYTHON
            ========================================================= */}

            <ProjectImportDialog
                open={importDialogOpen}
                canCreate={canCreateDevelopment}

                selectedFile={selectedImportFile}
                analysis={importAnalysis}

                projectName={importProjectName}
                projectDescription={importProjectDescription}
                entrypointPath={importEntrypointPath}

                analyzing={analyzingImport}
                confirming={confirmingImport}
                error={importError}

                onFileChange={changeImportFile}
                onProjectNameChange={setImportProjectName}
                onProjectDescriptionChange={setImportProjectDescription}
                onEntrypointChange={setImportEntrypointPath}

                onAnalyze={analyzeImport}
                onConfirm={confirmImport}
                onClose={closeImportDialog}
            />

            {/* =========================================================
                MODAL - EXECUTAR PROJETO DE DESENVOLVIMENTO
            ========================================================= */}

            <ProjectCheckoutHistoryModal
                project={checkoutHistoryProject}
                events={checkoutHistoryEvents}
                loading={loadingCheckoutHistory}
                error={checkoutHistoryError}
                onClose={closeCheckoutHistory}
            />

            {/* SAVANNAZ_PROJECT_CHECKOUT_V22_20261002:DEVELOPMENT_PAGE */}
            <ExecutionModal

                // Projeto selecionado para execução.
                // null mantém o modal fechado.
                project={
                    projectToExecute
                }


                // A mesma permissão utilizada anteriormente pelo JSX
                // embutido no Development.tsx.
                canExecute={
                    canExecuteDevelopment
                }


                // Agents retornados pelo endpoint de execução.
                agents={
                    executionAgents
                }


                // Agent atualmente selecionado.
                selectedAgentId={
                    selectedExecutionAgentId
                }


                // Estados operacionais.
                loadingAgents={
                    loadingExecutionAgents
                }

                executingProjectId={
                    executingProjectId
                }


                // Erro exibido exclusivamente dentro do modal.
                error={
                    executionError
                }


                // ========================================================
                // ALTERAÇÃO DO AGENT
                // ========================================================

                // Alteração do Agent e limpeza de eventual erro
                // agora pertencem ao hook de execução.
                onAgentChange={
                    changeExecutionAgent
                }


                // ========================================================
                // AÇÕES
                // ========================================================

                onClose={
                    closeExecutionModal
                }

                onExecute={
                    executeDevelopmentProject
                }
            />

            {/* =========================================================
                    MODAL - RELEASE / PUBLICAÇÃO
                ========================================================= */}

                <PublishModal

                    // Projeto atualmente preparado para publicação.
                    project={
                        projectToPublish
                    }


                    // Permissão efetiva do usuário autenticado.
                    canPublish={
                        canPublishDevelopment
                    }


                    // ========================================================
                    // PRÉVIA DO RELEASE
                    // ========================================================

                    preview={
                        releasePreview
                    }

                    loading={
                        loadingRelease
                    }

                    publishingProjectId={
                        publishingProjectId
                    }


                    // ========================================================
                    // DESTINO DO ROBOT
                    // ========================================================

                    releaseFolderId={
                        releaseFolderId
                    }

                    newReleaseFolder={
                        newReleaseFolder
                    }

                    releaseRobotName={
                        releaseRobotName
                    }


                    // ========================================================
                    // LIBRARIES
                    // ========================================================

                    releaseLibraryVersions={
                        releaseLibraryVersions
                    }

                    newReleaseLibraries={
                        newReleaseLibraries
                    }


                    // ========================================================
                    // CONFIRMAÇÃO / ERRO
                    // ========================================================

                    confirmation={
                        publishConfirmation
                    }

                    error={
                        publishError
                    }


                    // ========================================================
                    // DESTINO DO ROBOT
                    // ========================================================

                    onReleaseFolderChange={
                        setReleaseFolderId
                    }

                    onNewReleaseFolderChange={
                        setNewReleaseFolder
                    }

                    onReleaseRobotNameChange={
                        setReleaseRobotName
                    }


                    // ========================================================
                    // VERSÃO DE LIBRARY EXISTENTE
                    // ========================================================

                    // Alteração da versão de uma Library existente
                    // é controlada pelo domínio de Release.
                    onLibraryVersionChange={
                        changeLibraryVersion
                    }


                    // ========================================================
                    // NOVA LIBRARY - SELECIONAR / REMOVER
                    // ========================================================

                    // Seleciona ou remove um pacote próprio da lista
                    // de novas Libraries do Release.
                    onNewLibraryToggle={
                        toggleNewLibrary
                    }


                    // ========================================================
                    // NOVA LIBRARY - NOME
                    // ========================================================

                    // Atualiza o nome definitivo da nova Library.
                    onNewLibraryNameChange={
                        changeNewLibraryName
                    }


                    // ========================================================
                    // NOVA LIBRARY - VERSÃO
                    // ========================================================

                    // Atualiza a versão escolhida para a nova Library.
                    onNewLibraryVersionChange={
                        changeNewLibraryVersion
                    }


                    // ========================================================
                    // CONFIRMAÇÃO
                    // ========================================================

                    onConfirmationChange={
                        setPublishConfirmation
                    }


                    // ========================================================
                    // AÇÕES
                    // ========================================================

                    onClose={
                        closePublishConfirmation
                    }

                    onPublish={
                        publishProject
                    }
                />
        </>
    );
}

export default DevelopmentModals;
