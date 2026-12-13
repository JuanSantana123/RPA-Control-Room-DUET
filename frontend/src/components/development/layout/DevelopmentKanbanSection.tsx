// Quadro completo do Workflow / Kanban.
//
// A renderização das colunas e dos estados visuais do quadro
// agora pertence a KanbanBoard.tsx.
//
// Carregamento, movimentação e drag-and-drop pertencem
// ao hook useDevelopmentKanban.
//
// Development.tsx apenas conecta o board aos demais
// domínios da página, como Release e Card Details.
import KanbanBoard
    from "../kanban/KanbanBoard";

import type {
    DevelopmentViewMode,
} from "../../../types/development";
import type {
    CardDetailsController,
    CreationController,
    FiltersController,
    KanbanController,
    NavigationController,
    ReleaseController,
} from "./developmentControllers";

interface DevelopmentKanbanSectionProps {
    kanbanStages: KanbanController["kanbanStages"];
    loadingKanban: KanbanController["loadingKanban"];
    movingProjectId: KanbanController["movingProjectId"];
    draggedProjectId: KanbanController["draggedProjectId"];
    draggedSourceStageCode: KanbanController["draggedSourceStageCode"];
    dragOverStageId: KanbanController["dragOverStageId"];
    setDragOverStageId: KanbanController["setDragOverStageId"];
    moveProjectToStage: KanbanController["moveProjectToStage"];
    handleKanbanDragStart: KanbanController["handleKanbanDragStart"];
    handleKanbanDragEnd: KanbanController["handleKanbanDragEnd"];
    handleKanbanDrop: KanbanController["handleKanbanDrop"];
    showCreateForm: CreationController["showCreateForm"];
    openCardDetails: CardDetailsController["openCardDetails"];
    publishingProjectId: ReleaseController["publishingProjectId"];
    openPublishConfirmation: ReleaseController["openPublishConfirmation"];
    openProject: NavigationController["openProject"];
    viewMode: DevelopmentViewMode;
    showTrash: boolean;
    search: string;
    visibleKanbanStages: FiltersController["filteredKanbanStages"];
    canMoveDevelopmentStage: boolean;
    canPublishDevelopment: boolean;
}

function DevelopmentKanbanSection({
    kanbanStages,
    loadingKanban,
    movingProjectId,
    draggedProjectId,
    draggedSourceStageCode,
    dragOverStageId,
    setDragOverStageId,
    moveProjectToStage,
    handleKanbanDragStart,
    handleKanbanDragEnd,
    handleKanbanDrop,
    showCreateForm,
    openCardDetails,
    publishingProjectId,
    openPublishConfirmation,
    openProject,
    viewMode,
    showTrash,
    search,
    visibleKanbanStages,
    canMoveDevelopmentStage,
    canPublishDevelopment,
}: DevelopmentKanbanSectionProps) {

    return (
        <>
            {/* =============================================
                KANBAN / WORKFLOW
            ============================================= */}

            {!showTrash &&
                !showCreateForm &&
                viewMode === "kanban" && (

                <KanbanBoard

                    // ====================================================
                    // DADOS DO WORKFLOW
                    // ====================================================

                    stages={
                        kanbanStages
                    }

                    filteredStages={
                        visibleKanbanStages
                    }

                    search={
                        search
                    }


                    // ====================================================
                    // CARREGAMENTO
                    // ====================================================

                    loading={
                        loadingKanban
                    }


                    // ====================================================
                    // DRAG-AND-DROP
                    // ====================================================

                    dragOverStageId={
                        dragOverStageId
                    }

                    draggedSourceStageCode={
                        draggedSourceStageCode
                    }

                    movingProjectId={
                        movingProjectId
                    }

                    draggedProjectId={
                        draggedProjectId
                    }


                    // ====================================================
                    // PERMISSÕES
                    // ====================================================

                    canMoveDevelopmentStage={
                        canMoveDevelopmentStage
                    }

                    canPublishDevelopment={
                        canPublishDevelopment
                    }


                    // ====================================================
                    // RELEASE
                    // ====================================================

                    publishingProjectId={
                        publishingProjectId
                    }


                    // ====================================================
                    // EVENTOS DAS COLUNAS
                    // ====================================================

                    onDragOverStage={
                        setDragOverStageId
                    }

                    onDrop={
                        handleKanbanDrop
                    }

                    onMoveProject={moveProjectToStage}


                    // ====================================================
                    // EVENTOS DOS CARDS
                    // ====================================================

                    onCardDragStart={
                        handleKanbanDragStart
                    }

                    onCardDragEnd={
                        handleKanbanDragEnd
                    }


                    // ====================================================
                    // AÇÕES DOS CARDS
                    // ====================================================

                    onOpenDetails={
                        openCardDetails
                    }

                    onOpenStudio={
                        openProject
                    }

                    onPublish={
                        openPublishConfirmation
                    }
                />
            )}
        </>
    );
}

export default DevelopmentKanbanSection;
