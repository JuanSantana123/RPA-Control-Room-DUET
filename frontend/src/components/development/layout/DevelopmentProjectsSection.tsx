// Grade responsável pela visualização dos projetos ativos.
//
// O componente permanece visual.
//
// Development.tsx conecta a grade à navegação do Studio,
// ao menu visual e aos hooks responsáveis pelas operações
// dos AutomationProjects.
import ProjectGrid
    from "../projects/ProjectGrid";

import type {
    DevelopmentProject,
    DevelopmentViewMode,
    ProjectMenuState,
} from "../../../types/development";
import type {
    CheckoutHistoryController,
    CheckoutOverviewController,
    CreationController,
    DataController,
    ExecutionController,
    ExternalIdeController,
    NavigationController,
} from "./developmentControllers";

interface DevelopmentProjectsSectionProps {
    projects: DataController["projects"];
    loading: DataController["loading"];
    executingProjectId: ExecutionController["executingProjectId"];
    openExecutionModal: ExecutionController["openExecutionModal"];
    openingIdeProjectId: ExternalIdeController["openingIdeProjectId"];
    openExternalIde: ExternalIdeController["openExternalIde"];
    checkoutStates: CheckoutOverviewController["checkoutStates"];
    openCheckoutHistory: CheckoutHistoryController["openCheckoutHistory"];
    showCreateForm: CreationController["showCreateForm"];
    openProject: NavigationController["openProject"];
    toggleProjectMenu: NavigationController["toggleProjectMenu"];
    viewMode: DevelopmentViewMode;
    showTrash: boolean;
    projectMenu: ProjectMenuState | null;
    visibleProjects: DevelopmentProject[];
    canDeleteDevelopment: boolean;
    canExecuteDevelopment: boolean;
    canOpenExternalIde: boolean;
}

function DevelopmentProjectsSection({
    projects,
    loading,
    executingProjectId,
    openExecutionModal,
    openingIdeProjectId,
    openExternalIde,
    checkoutStates,
    openCheckoutHistory,
    showCreateForm,
    openProject,
    toggleProjectMenu,
    viewMode,
    showTrash,
    projectMenu,
    visibleProjects,
    canDeleteDevelopment,
    canExecuteDevelopment,
    canOpenExternalIde,
}: DevelopmentProjectsSectionProps) {

    return (
        <>
            {/* =============================================
                    PROJETOS ATIVOS
                ============================================= */}

                {!showTrash &&
                    !showCreateForm &&
                    viewMode === "projects" && (

                    <ProjectGrid

                        // ====================================================
                        // PROJETOS
                        // ====================================================
                        //
                        // A pesquisa continua sendo aplicada pelo
                        // Development.tsx.
                        // ====================================================

                        projects={
                            visibleProjects
                        }


                        // Quantidade real antes do filtro.
                        //
                        // Permite ao componente diferenciar:
                        //
                        // - nenhum projeto criado;
                        // - pesquisa sem resultado.
                        totalProjectCount={
                            projects.length
                        }


                        // ====================================================
                        // CARREGAMENTO
                        // ====================================================

                        loading={
                            loading
                        }


                        // ====================================================
                        // PERMISSÕES
                        // ====================================================

                        canDelete={
                            canDeleteDevelopment
                        }

                        canExecute={
                            canExecuteDevelopment
                        }




                        checkoutStates={
                            checkoutStates
                        }
canOpenExternalIde={
                            canOpenExternalIde
                        }

                        // ====================================================
                        // MENU DE OPÇÕES
                        // ====================================================

                        openMenuProjectId={
                            projectMenu?.projectId ??
                            null
                        }


                        // ====================================================
                        // EXECUÇÃO
                        // ====================================================

                        executingProjectId={
                            executingProjectId
                        }

                        openingIdeProjectId={
                            openingIdeProjectId
                        }


                        // ====================================================
                        // MENU
                        // ====================================================
                        //
                        // O cálculo de posição e o Portal continuam sendo
                        // responsabilidade do Development.tsx.
                        // ====================================================

                        onToggleMenu={
                            toggleProjectMenu
                        }


                        // ====================================================
                        // STUDIO
                        // ====================================================

                        onOpenStudio={
                            openProject
                        }

                        onOpenExternalIde={
                            openExternalIde
                        }


                        // ====================================================
                        // EXECUÇÃO
                        // ====================================================

                        onExecute={
                            openExecutionModal
                        }


                        onOpenCheckoutHistory={
                            openCheckoutHistory
                        }
/>
                )}
        </>
    );
}

export default DevelopmentProjectsSection;
