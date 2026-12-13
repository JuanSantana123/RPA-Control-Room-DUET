// Cabeçalho, navegação, feedback e pesquisa da área
// principal de projetos de Desenvolvimento.
//
// Estados e ações continuam sendo controlados pela página.
import DevelopmentProjectToolbar
    from "../projects/DevelopmentProjectToolbar";

import DevelopmentFiltersBar from "../projects/DevelopmentFiltersBar";

import type { Dispatch, SetStateAction } from "react";
import type {
    DevelopmentProject,
    DevelopmentViewMode,
} from "../../../types/development";
import type {
    DevelopmentOriginFilter,
    DevelopmentSort,
    DevelopmentStatusFilter,
} from "../projects/DevelopmentFiltersBar";
import type {
    CreationController,
    DataController,
    ExecutionController,
    ImportController,
    NavigationController,
    TrashController,
} from "./developmentControllers";

interface DevelopmentControlsProps {
    projects: DataController["projects"];
    error: DataController["error"];
    executionMessage: ExecutionController["executionMessage"];
    trashProjects: TrashController["trashProjects"];
    showCreateForm: CreationController["showCreateForm"];
    openCreateForm: CreationController["openCreateForm"];
    openImportDialog: ImportController["openImportDialog"];
    abrirLixeira: NavigationController["abrirLixeira"];
    voltarProjetos: NavigationController["voltarProjetos"];
    mostrarListaProjetos: NavigationController["mostrarListaProjetos"];
    mostrarKanban: NavigationController["mostrarKanban"];
    viewMode: DevelopmentViewMode;
    showTrash: boolean;
    search: string;
    setSearch: Dispatch<SetStateAction<string>>;
    successMessage: string;
    statusFilter: DevelopmentStatusFilter;
    setStatusFilter: Dispatch<SetStateAction<DevelopmentStatusFilter>>;
    originFilter: DevelopmentOriginFilter;
    setOriginFilter: Dispatch<SetStateAction<DevelopmentOriginFilter>>;
    projectSort: DevelopmentSort;
    setProjectSort: Dispatch<SetStateAction<DevelopmentSort>>;
    visibleProjects: DevelopmentProject[];
    visibleKanbanProjectCount: number;
    canViewTrash: boolean;
    canCreateDevelopment: boolean;
}

function DevelopmentControls({
    projects,
    error,
    executionMessage,
    trashProjects,
    showCreateForm,
    openCreateForm,
    openImportDialog,
    abrirLixeira,
    voltarProjetos,
    mostrarListaProjetos,
    mostrarKanban,
    viewMode,
    showTrash,
    search,
    setSearch,
    successMessage,
    statusFilter,
    setStatusFilter,
    originFilter,
    setOriginFilter,
    projectSort,
    setProjectSort,
    visibleProjects,
    visibleKanbanProjectCount,
    canViewTrash,
    canCreateDevelopment,
}: DevelopmentControlsProps) {

    return (
        <>
            {/* =============================================
                    CABEÇALHO / NAVEGAÇÃO / PESQUISA
                ============================================= */}

                <DevelopmentProjectToolbar

                    // ========================================================
                    // VISUALIZAÇÃO
                    // ========================================================

                    viewMode={
                        viewMode
                    }

                    showTrash={
                        showTrash
                    }

                    creationOpen={
                        showCreateForm
                    }


                    // ========================================================
                    // PERMISSÕES
                    // ========================================================

                    canViewTrash={
                        canViewTrash
                    }

                    canCreateDevelopment={
                        canCreateDevelopment
                    }


                    // ========================================================
                    // FEEDBACK
                    // ========================================================

                    error={
                        error
                    }

                    // Prioriza o feedback específico da execução.
                    // Quando não houver execução recente, utiliza o feedback
                    // geral produzido por outras operações da página.
                    executionMessage={
                        executionMessage ||
                        successMessage
                    }


                    // ========================================================
                    // PESQUISA
                    // ========================================================

                    search={
                        search
                    }

                    onSearchChange={
                        setSearch
                    }


                    // ========================================================
                    // CONTADORES
                    // ========================================================

                    projectCount={
                        projects.length
                    }

                    trashProjectCount={
                        trashProjects.length
                    }

                    kanbanProjectCount={
                        visibleKanbanProjectCount
                    }


                    // ========================================================
                    // NAVEGAÇÃO
                    // ========================================================

                    onShowProjects={
                        mostrarListaProjetos
                    }

                    onShowKanban={
                        mostrarKanban
                    }

                    onOpenTrash={
                        abrirLixeira
                    }

                    onBackFromTrash={
                        voltarProjetos
                    }


                    // ========================================================
                    // NOVO PROJETO
                    // ========================================================

                    // O hook passa a controlar a abertura e a
                    // inicialização limpa do formulário.
                    onCreateProject={
                        openCreateForm
                    }

                    onImportProject={
                        openImportDialog
                    }
                />

            {!showTrash && !showCreateForm && (
                <DevelopmentFiltersBar
                    status={statusFilter}
                    origin={originFilter}
                    sort={projectSort}
                    visibleCount={visibleProjects.length}
                    totalCount={projects.length}
                    onStatusChange={setStatusFilter}
                    onOriginChange={setOriginFilter}
                    onSortChange={setProjectSort}
                    onReset={() => {
                        setStatusFilter("all");
                        setOriginFilter("all");
                        setProjectSort("updated-desc");
                    }}
                />
            )}
        </>
    );
}

export default DevelopmentControls;
