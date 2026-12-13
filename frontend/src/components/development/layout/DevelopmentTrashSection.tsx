// Grade responsável exclusivamente pela visualização
// dos AutomationProjects presentes na Lixeira.
//
// O componente permanece exclusivamente visual.
//
// Carregamento, restauração e exclusão permanente pertencem
// ao hook useDevelopmentTrash.
//
// Development.tsx controla somente a navegação para a Lixeira
// e sua integração com a coleção principal.
import TrashProjectGrid
    from "../trash/TrashProjectGrid";

import type {
    FiltersController,
    TrashController,
} from "./developmentControllers";

interface DevelopmentTrashSectionProps {
    trashProjects: TrashController["trashProjects"];
    loadingTrash: TrashController["loadingTrash"];
    restoringProjectId: TrashController["restoringProjectId"];
    permanentlyDeletingProjectId: TrashController["permanentlyDeletingProjectId"];
    restoreProject: TrashController["restoreProject"];
    permanentlyDeleteProject: TrashController["permanentlyDeleteProject"];
    filteredTrashProjects: FiltersController["filteredTrashProjects"];
    showTrash: boolean;
    canRestoreDevelopment: boolean;
    canPermanentDeleteDevelopment: boolean;
}

function DevelopmentTrashSection({
    trashProjects,
    loadingTrash,
    restoringProjectId,
    permanentlyDeletingProjectId,
    restoreProject,
    permanentlyDeleteProject,
    filteredTrashProjects,
    showTrash,
    canRestoreDevelopment,
    canPermanentDeleteDevelopment,
}: DevelopmentTrashSectionProps) {

    return (
        <>
            {/* =============================================
                LIXEIRA
            ============================================= */}

            {showTrash && (

                <TrashProjectGrid

                    // ====================================================
                    // PROJETOS
                    // ====================================================
                    //
                    // A filtragem pela pesquisa continua sendo feita
                    // pelo Development.tsx.
                    // ====================================================

                    projects={
                        filteredTrashProjects
                    }


                    // Quantidade sem o filtro da pesquisa.
                    //
                    // O componente usa esse valor para diferenciar:
                    //
                    // - Lixeira realmente vazia;
                    // - pesquisa sem resultados.
                    totalProjectCount={
                        trashProjects.length
                    }


                    // ====================================================
                    // ESTADO DE CARREGAMENTO
                    // ====================================================

                    loading={
                        loadingTrash
                    }


                    // ====================================================
                    // PERMISSÕES
                    // ====================================================

                    canRestore={
                        canRestoreDevelopment
                    }

                    canPermanentDelete={
                        canPermanentDeleteDevelopment
                    }


                    // ====================================================
                    // OPERAÇÕES EM ANDAMENTO
                    // ====================================================

                    restoringProjectId={
                        restoringProjectId
                    }

                    permanentlyDeletingProjectId={
                        permanentlyDeletingProjectId
                    }


                    // ====================================================
                    // AÇÕES
                    // ====================================================
                    //
                    // As funções continuam no Development.tsx porque elas
                    // executam chamadas HTTP e alteram o estado global.
                    // ====================================================

                    onRestore={
                        restoreProject
                    }

                    onPermanentDelete={
                        permanentlyDeleteProject
                    }
                />
            )}
        </>
    );
}

export default DevelopmentTrashSection;
