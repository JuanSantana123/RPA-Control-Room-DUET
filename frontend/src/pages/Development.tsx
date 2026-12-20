
    // ============================================================
    // MÓDULOS - DEVELOPMENT
    // ============================================================
    //
    // Os contratos de dados, utilitários de data/hora e tratamento
    // de erros foram extraídos desta página para módulos próprios.
    //
    // Development.tsx continua responsável pela orquestração da
    // página, mas deixa de concentrar responsabilidades que podem
    // ser reutilizadas por componentes e hooks.
    // ============================================================


    // Tipos compartilhados pela área de Desenvolvimento.
    import type {
    DevelopmentViewMode,
    ProjectMenuState,
    } from "../types/development";



    // Hook responsável exclusivamente pelos dados derivados
    // da pesquisa da área de Desenvolvimento.
    //
    // A página continua sendo dona dos arrays originais;
    // o hook devolve somente as versões filtradas.
    import useDevelopmentFilters
        from "../hooks/development/useDevelopmentFilters";


    // ============================================================
    // EXECUÇÃO DE PROJETOS DE DESENVOLVIMENTO
    // ============================================================
    //
    // Centraliza:
    //     - seleção do projeto;
    //     - carregamento dos Agents;
    //     - seleção do Agent;
    //     - envio da execução;
    //     - estados e feedback do modal.
    //
    // Development.tsx apenas conecta esse fluxo aos componentes.
    // SAVANNAZ_PROJECT_CHECKOUT_V22_20261002:DEVELOPMENT_PAGE
import useDevelopmentCheckoutOverview
    from "../hooks/development/useDevelopmentCheckoutOverview";
import useProjectCheckoutHistory
    from "../hooks/development/useProjectCheckoutHistory";

import useDevelopmentExecution
        from "../hooks/development/useDevelopmentExecution";

    // ============================================================
    // IDE EXTERNA
    // ============================================================
    //
    // Orquestra a abertura do AutomationProject através do
    // SAVANNAZ Developer Bridge sem acoplar Development.tsx
    // a uma IDE específica.
    // ============================================================

    import useExternalIde
        from "../hooks/development/useExternalIde";
    // ============================================================
    // LIXEIRA DE PROJETOS DE DESENVOLVIMENTO
    // ============================================================
    //
    // Centraliza:
    //     - carregamento da Lixeira;
    //     - restauração;
    //     - exclusão permanente;
    //     - estados operacionais dessas ações.
    //
    // A navegação visual para entrar/sair da Lixeira continua
    // sendo responsabilidade do Development.tsx.
    import useDevelopmentTrash
        from "../hooks/development/useDevelopmentTrash";

    // ============================================================
    // DETALHES DOS CARDS DO KANBAN
    // ============================================================
    //
    // Centraliza:
    //     - responsáveis;
    //     - datas;
    //     - esforço estimado;
    //     - comentários;
    //     - carregamento e persistência do painel.
    //
    // CardDetailsPanel permanece exclusivamente visual.
    // Development.tsx fornece apenas a permissão e a atualização
    // do Kanban necessária depois de uma alteração.
    import useDevelopmentCardDetails
        from "../hooks/development/useDevelopmentCardDetails";


    // ============================================================
    // RELEASE / PUBLICAÇÃO
    // ============================================================
    //
    // Centraliza:
    //     - preview do Release;
    //     - destino do Robot;
    //     - versões das Libraries;
    //     - novas Libraries;
    //     - confirmação;
    //     - publicação;
    //     - estados operacionais do modal.
    //
    // Development.tsx permanece responsável apenas por conectar
    // o fluxo de Release ao Kanban, à lista de projetos e ao
    // feedback geral da página.
    import useDevelopmentRelease
        from "../hooks/development/useDevelopmentRelease";


    // ============================================================
    // CRIAÇÃO DE AUTOMATION PROJECT
    // ============================================================
    //
    // Centraliza:
    //     - abertura e fechamento do formulário;
    //     - origem Novo Robô / Robô existente;
    //     - estrutura de Robôs de Produção;
    //     - dados da demanda;
    //     - criação do AutomationProject;
    //     - limpeza do formulário.
    //
    // Development.tsx continua sendo dono da lista oficial
    // de projetos e do Workflow.
    import useDevelopmentProjectCreation
        from "../hooks/development/useDevelopmentProjectCreation";


    // ============================================================
    // IMPORTAÇÃO DE AUTOMATION PROJECT
    // ============================================================
    //
    // O hook mantém o fluxo analyze/confirm fora da página.
    // O AutomationProject só é criado depois da escolha explícita
    // do EntryPoint pelo usuário.
    // ============================================================
    import useDevelopmentProjectImport
        from "../hooks/development/useDevelopmentProjectImport";


    // ============================================================
    // WORKFLOW / KANBAN
    // ============================================================
    //
    // Centraliza:
    //     - carregamento do board;
    //     - stages do Workflow;
    //     - movimentação entre stages;
    //     - drag-and-drop;
    //     - estados operacionais de movimentação.
    //
    // Development.tsx continua responsável pela navegação visual
    // entre Projetos, Kanban e Lixeira.
    import useDevelopmentKanban
        from "../hooks/development/useDevelopmentKanban";


    // ============================================================
    // AÇÕES DOS PROJETOS ATIVOS
    // ============================================================
    //
    // Centraliza operações de domínio executadas sobre projetos
    // ativos, começando pelo soft delete.
    //
    // Development.tsx continua responsável pela coleção oficial
    // de projetos e pelo estado visual do menu de opções.
    import useDevelopmentProjectActions
        from "../hooks/development/useDevelopmentProjectActions";

    // ============================================================
    // DADOS E INICIALIZAÇÃO DE DEVELOPMENT
    // ============================================================
    //
    // Centraliza:
    //     - permissões efetivas;
    //     - carregamento inicial;
    //     - projetos ativos;
    //     - loading;
    //     - erro global de carregamento;
    //     - atualização da coleção de projetos.
    //
    // Development.tsx passa a consumir esses dados e permanece
    // responsável pela composição/orquestração da interface.
    import useDevelopmentData
        from "../hooks/development/useDevelopmentData";
    import PageHeader
        from "../components/ui/PageHeader";



    import DevelopmentOverview
        from "../components/development/DevelopmentOverview";

    import {
        type DevelopmentOriginFilter,
        type DevelopmentSort,
        type DevelopmentStatusFilter,
    } from "../components/development/projects/DevelopmentFiltersBar";

    import FeedbackBanner
        from "../components/ui/FeedbackBanner";



    import {
    } from "lucide-react";

    import {
        useEffect,
        useMemo,
        useRef,
        useState,
    } from "react";

    import useDevelopmentNavigation
        from "../hooks/development/useDevelopmentNavigation";

    // Seções visuais da página. Estados e ações continuam
    // sendo controlados aqui e pelos hooks especializados.
    import DevelopmentControls
        from "../components/development/layout/DevelopmentControls";
    import DevelopmentCreateSection
        from "../components/development/layout/DevelopmentCreateSection";
    import DevelopmentTrashSection
        from "../components/development/layout/DevelopmentTrashSection";
    import DevelopmentProjectsSection
        from "../components/development/layout/DevelopmentProjectsSection";
    import DevelopmentKanbanSection
        from "../components/development/layout/DevelopmentKanbanSection";
    import DevelopmentModals
        from "../components/development/layout/DevelopmentModals";
import { t } from "../i18n/index.ts";


    // ============================================================
    // PÁGINA - DESENVOLVIMENTO
    // ============================================================

    interface DevelopmentProps {
        embedded?: boolean;
        initialAction?: "new-project";
    }

    function Development({ embedded = false, initialAction }: DevelopmentProps) {



        // ========================================================
        // ESTADOS
        // ========================================================


        // Texto usado para filtrar projetos.
        const [search, setSearch] =
            useState("");

        const [statusFilter, setStatusFilter] =
            useState<DevelopmentStatusFilter>("all");

        const [originFilter, setOriginFilter] =
            useState<DevelopmentOriginFilter>("all");

        const [projectSort, setProjectSort] =
            useState<DevelopmentSort>("updated-desc");


        // Mensagem geral de sucesso da área de Desenvolvimento.
        //
        // Diferente de executionError, este estado não pertence
        // exclusivamente ao fluxo de execução.
        //
        // Pode ser utilizado por operações concluídas pela página,
        // como a publicação de um Release.
        const [successMessage, setSuccessMessage] =
            useState("");


        // ========================================================
        // DADOS / INICIALIZAÇÃO
        // ========================================================
        //
        // A fonte oficial dos projetos ativos, permissões,
        // carregamento e erro estrutural da área passa a ser:
        //
        // hooks/development/useDevelopmentData.ts
        //
        // Os demais hooks recebem esses dados por composição,
        // sem conhecer como /auth/me ou /development/projects
        // são carregados.
        // ========================================================

        const {
            projects,
            setProjects,

            loading,

            error,
            setError,

            permissions,
            permissionsLoaded,

            loadProjects,
        } = useDevelopmentData();
        // Permissões utilizadas nesta página.
        const canViewDevelopment =
            permissions.includes("Development:view");

        const canCreateDevelopment =
            permissions.includes("Development:create");

        const canDeleteDevelopment =
            permissions.includes("Development:delete");

        const canViewTrash =
            permissions.includes("Development:trash_view");

        const canRestoreDevelopment =
            permissions.includes("Development:restore");

        const canPermanentDeleteDevelopment =
            permissions.includes("Development:permanent_delete");

        const canMoveDevelopmentStage =
            permissions.includes("Development:move_stage");



        const canPublishDevelopment =
        permissions.includes("Development:publish");


        //
        const canEditDevelopment =
    permissions.includes("Development:edit");


    // ========================================================
    // IDE EXTERNA
    // ========================================================
    //
    // Para editar o Workspace por uma IDE externa o usuário
    // precisa ter as mesmas capacidades fundamentais usadas
    // pelo fluxo de Desenvolvimento:
    //
    // - visualizar Development;
    // - editar Development;
    // - realizar Checkout.
    //
    // O backend valida novamente essas permissões.
    // Esta verificação aqui controla apenas a disponibilidade
    // da ação na interface.
    // ========================================================

    const canCheckoutDevelopment =
        permissions.includes(
            "Development:checkout"
        );


    const canOpenExternalIde =
        canViewDevelopment &&
        canEditDevelopment &&
        canCheckoutDevelopment;


    // Para executar também continua sendo necessária
    // a permissão específica de execução.
    const canExecuteDevelopment =
        canEditDevelopment &&
        permissions.includes("Executions:execute");
        // Controla qual menu de três pontos está atualmente aberto.
        //
        // null:
        //     nenhum menu aberto.
        const [projectMenu, setProjectMenu] =
            useState<ProjectMenuState | null>(
                null
            );




        // EXECUÇÃO DE DESENVOLVIMENTO
        // ========================================================
        //
        // Todo o estado e a orquestração específica de execução
        // pertencem agora a:
        //
        // hooks/development/useDevelopmentExecution.ts
        //
        // A página mantém somente a conexão entre:
        //     - permissões;
        //     - ProjectGrid;
        //     - ExecutionModal;
        //     - feedback do toolbar.
        // ========================================================

        const {
            projectToExecute,
            executionAgents,
            selectedExecutionAgentId,
            loadingExecutionAgents,
            executingProjectId,
            executionError,
            executionMessage,

            openExecutionModal,
            closeExecutionModal,
            changeExecutionAgent,
            executeDevelopmentProject,
        } = useDevelopmentExecution({
            canExecuteDevelopment,
        });



        // ========================================================
        // IDE EXTERNA
        // ========================================================
        //
        // Toda a orquestração específica da abertura em IDE externa
        // permanece isolada no hook useExternalIde.
        //
        // Development.tsx apenas fornece:
        //
        // - a permissão efetiva;
        // - feedback global de erro;
        // - feedback global de sucesso.
        //
        // A escolha da IDE e a sincronização de arquivos não
        // pertencem a esta página.
        // ========================================================

        const {
            openingIdeProjectId,
            openExternalIde,
        } = useExternalIde({
            canOpenExternalIde,

            onError: (message) => {

                setError(
                    message
                );
            },

            onSuccess: (message) => {

                setSuccessMessage(
                    message
                );
            },
        });


        // SAVANNAZ_PROJECT_CHECKOUT_V22_20261002:DEVELOPMENT_PAGE
        const { checkoutStates } = useDevelopmentCheckoutOverview({
            enabled: permissionsLoaded && canViewDevelopment,
        });

        const {
            checkoutHistoryProject,
            checkoutHistoryEvents,
            loadingCheckoutHistory,
            checkoutHistoryError,
            openCheckoutHistory,
            closeCheckoutHistory,
        } = useProjectCheckoutHistory();

        // ==============================   ==========================
        // ESTADOS - VISUALIZAÇÃO / KANBAN
        // ========================================================

        const [viewMode, setViewMode] =
            useState<DevelopmentViewMode>(
                "projects"
            );


        // ========================================================
        // ESTADOS - LIXEIRA
        // ========================================================

        // false:
        //     mostra os projetos ativos.
        //
        // true:
        //     mostra os projetos que estão na Lixeira.
        const [showTrash, setShowTrash] =
            useState(false);


        // ========================================================
        // OPERAÇÕES DA LIXEIRA
        // ========================================================
        //
        // Persistência e estados operacionais da Lixeira agora
        // pertencem a useDevelopmentTrash.
        //
        // Development.tsx continua dono de:
        //     - showTrash;
        //     - navegação entre as visualizações;
        //     - search;
        //     - lista oficial de projetos ativos.
        // ========================================================

        const {
            trashProjects,
            loadingTrash,
            restoringProjectId,
            permanentlyDeletingProjectId,

            loadTrash,
            restoreProject,
            permanentlyDeleteProject,
        } = useDevelopmentTrash({

            canViewTrash,
            canRestoreDevelopment,
            canPermanentDeleteDevelopment,


            // Quando um projeto é restaurado, o hook devolve
            // o objeto confirmado pelo backend.
            //
            // A lista principal continua pertencendo à página.
            onProjectRestored: (restoredProject) => {

                setProjects((current) => [
                    restoredProject,

                    ...current.filter(
                        (item) =>
                            item.id !== restoredProject.id
                    ),
                ]);
            },


            // Os erros da Lixeira continuam aparecendo no mesmo
            // feedback global utilizado atualmente pela página.
            onError: (message) => {

                setError(
                    message
                );
            },
        });







        // ========================================================
        // AÇÕES DOS PROJETOS ATIVOS
        // ========================================================
        //
        // Operações de domínio sobre AutomationProjects ativos
        // pertencem agora a:
        //
        // hooks/development/useDevelopmentProjectActions.ts
        //
        // Development.tsx continua responsável por:
        //     - coleção oficial `projects`;
        //     - feedback global;
        //     - estado visual do menu de opções.
        // ========================================================

        const {
            deletingProjectId,
            deleteProject,
        } = useDevelopmentProjectActions({

            canDeleteDevelopment,


            // O hook informa somente que o backend confirmou
            // o soft delete.
            //
            // A coleção oficial continua pertencendo à página.
            onProjectDeleted: (deletedProject) => {

                setProjects((current) =>
                    current.filter(
                        (item) =>
                            item.id !== deletedProject.id
                    )
                );
            },


            // O menu é responsabilidade visual do container.
            //
            // Assim que a exclusão for confirmada pelo usuário,
            // fechamos o ProjectOptionsMenu.
            onBeforeDelete: () => {

                setProjectMenu(
                    null
                );
            },


            // Mantemos o mesmo feedback global já utilizado
            // pelas demais operações da página.
            onError: (message) => {

                setError(
                    message
                );
            },
        });


        // ========================================================
        // WORKFLOW / KANBAN
        // ========================================================
        //
        // O estado operacional e as ações específicas do Workflow
        // pertencem agora a:
        //
        // hooks/development/useDevelopmentKanban.ts
        //
        // Development.tsx continua responsável por:
        //     - navegação entre as visualizações;
        //     - lista oficial de AutomationProjects;
        //     - pesquisa;
        //     - conexão do Kanban com Release e Card Details.
        // ========================================================

        const {
            kanbanStages,
            loadingKanban,
            movingProjectId,

            draggedProjectId,
            draggedSourceStageCode,
            dragOverStageId,

            setDragOverStageId,

            loadKanban,
            moveProjectToStage,

            handleKanbanDragStart,
            handleKanbanDragEnd,
            handleKanbanDrop,
        } = useDevelopmentKanban({

            canViewDevelopment,
            canMoveDevelopmentStage,


            // A lista oficial da visualização de Projetos continua
            // pertencendo ao Development.tsx.
            //
            // Quando o PATCH devolver o projeto atualizado,
            // substituímos somente aquele AutomationProject.
            onProjectMoved: (movedProject) => {

                setProjects((current) =>
                    current.map(
                        (item) =>
                            item.id === movedProject.id
                                ? movedProject
                                : item
                    )
                );
            },


            // O feedback HTTP continua centralizado na página.
            onError: (message) => {

                setError(
                    message
                );
            },
        });


        // ========================================================
        // CRIAÇÃO DE AUTOMATION PROJECT
        // ========================================================
        //
        // Todo o estado e a orquestração específicos da criação
        // pertencem agora a:
        //
        // hooks/development/useDevelopmentProjectCreation.ts
        //
        // Development.tsx continua responsável por:
        //     - lista oficial de projetos ativos;
        //     - Workflow / Kanban;
        //     - feedback global da página.
        // ========================================================

        const {
            showCreateForm,

            projectOriginMode,
            baseRobotId,

            originFolders,
            originRobots,
            selectedOriginFolderId,
            originRobotsError,

            newProjectName,
            newProjectDescription,

            creatingProject,

            setProjectOriginMode,
            setBaseRobotId,
            setSelectedOriginFolderId,
            setNewProjectName,
            setNewProjectDescription,

            openCreateForm,
            closeCreateForm,
            createProject,
        } = useDevelopmentProjectCreation({

            canCreateDevelopment,


            // O hook recebe apenas a informação necessária para
            // decidir se o Workflow precisa ser atualizado.
            isKanbanView:
                viewMode === "kanban",


            // Development.tsx continua dono da coleção oficial
            // de AutomationProjects ativos.
            onProjectCreated: (project) => {

                setProjects((current) => [
                    project,

                    ...current.filter(
                        (item) =>
                            item.id !== project.id
                    ),
                ]);
            },


            // Depois da criação, o hook de criação solicita
            // atualização ao domínio responsável pelo Workflow.
            onRefreshKanban:
                loadKanban,


            // Feedback geral continua pertencendo à página.
            onError: (message) => {

                setError(
                    message
                );
            },
        });


        // ========================================================
        // IMPORTAÇÃO DE AUTOMATION PROJECT
        // ========================================================
        //
        // O hook controla o upload temporário, a análise do ZIP,
        // a escolha obrigatória do EntryPoint e a confirmação final.
        // Development.tsx continua dono da coleção oficial.
        // ========================================================

        const {
            importDialogOpen,
            selectedImportFile,
            importAnalysis,

            importProjectName,
            importProjectDescription,
            importEntrypointPath,

            analyzingImport,
            confirmingImport,
            importError,

            openImportDialog,
            closeImportDialog,

            changeImportFile,
            setImportProjectName,
            setImportProjectDescription,
            setImportEntrypointPath,

            analyzeImport,
            confirmImport,
        } = useDevelopmentProjectImport({
            canCreateDevelopment,

            isKanbanView:
                viewMode === "kanban",

            onProjectImported: (project) => {
                setProjects((current) => [
                    project,
                    ...current.filter(
                        (item) =>
                            item.id !== project.id
                    ),
                ]);

                setSuccessMessage(
                    t("Projeto \"{name}\" importado com sucesso.", { name: project.name })
                );
            },

            onRefreshKanban:
                loadKanban,
        });


        const initialActionHandled = useRef(false);

        useEffect(() => {
            if (
                initialAction === "new-project" &&
                permissionsLoaded &&
                canCreateDevelopment &&
                !initialActionHandled.current
            ) {
                initialActionHandled.current = true;
                openCreateForm();
            }
        }, [canCreateDevelopment, initialAction, openCreateForm, permissionsLoaded]);

        // ========================================================
        // DETALHES DOS CARDS DO KANBAN
        // ========================================================
        //
        // Estados, carregamento e persistência do painel foram
        // isolados em useDevelopmentCardDetails.
        //
        // A página fornece somente:
        //     - a permissão efetiva de edição;
        //     - a atualização oficial do Kanban.
        //
        // Isso mantém o hook independente da implementação interna
        // do board e evita duplicação da lógica de atualização.
        // ========================================================

        const {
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

            openCardDetails,
            closeCardDetails,
            saveCardDetails,
            addCardComment,
            uploadCommentAttachment,
            removeCommentAttachment,
        } = useDevelopmentCardDetails({
            canEditDevelopment,

            // Alterações de planejamento podem refletir nos cards,
            // então solicitamos nova leitura do board.
            onRefreshKanban:
                loadKanban,
        });




        // ========================================================
        // RELEASE / PUBLICAÇÃO
        // ========================================================
        //
        // Todo o estado e a orquestração específica do Release
        // pertencem agora a:
        //
        // hooks/development/useDevelopmentRelease.ts
        //
        // Development.tsx permanece responsável por:
        //     - lista oficial de projetos ativos;
        //     - atualização oficial do Kanban;
        //     - feedback geral da página.
        //
        // O PublishModal recebe apenas os dados e callbacks
        // devolvidos pelo hook.
        // ========================================================

        const {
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

            openPublishConfirmation,
            closePublishConfirmation,
            publishProject,
        } = useDevelopmentRelease({

            canPublishDevelopment,


            // A lista oficial de AutomationProjects continua
            // pertencendo ao Development.tsx.
            //
            // Depois do Release, removemos apenas o projeto
            // confirmado pelo backend como publicado.
            onProjectPublished: (publishedProject) => {

                setProjects((current) =>
                    current.filter(
                        (item) =>
                            item.id !==
                            publishedProject.id
                    )
                );
            },

            // Depois da publicação, o domínio de Release solicita
            // atualização ao hook responsável pelo Workflow.
            onRefreshKanban:
                loadKanban,


            // Feedback positivo geral continua pertencendo
            // à página e aparece no toolbar.
            onSuccess: (message) => {

                setSuccessMessage(
                    message
                );
            },


            // O erro global também permanece sendo estado
            // da página.
            onGlobalError: (message) => {

                setError(
                    message
                );
            },
        });


        // ========================================================
        // FILTROS DERIVADOS DA PESQUISA
        // ========================================================
        //
        // Toda a lógica de filtragem foi isolada no hook:
        //
        // hooks/development/useDevelopmentFilters.ts
        //
        // Development.tsx continua sendo responsável pelos
        // estados originais:
        //     - search;
        //     - projects;
        //     - kanbanStages;
        //     - trashProjects.
        //
        // O hook devolve somente dados derivados.
        // ========================================================

        const {
            filteredProjects,
            filteredKanbanStages,
            filteredTrashProjects,
        } = useDevelopmentFilters({
            search,
            projects,
            kanbanStages,
            trashProjects,
        });

        const visibleProjects = useMemo(() => {
            const result = filteredProjects.filter((project) => {
                const matchesStatus = statusFilter === "all" || project.status === statusFilter;
                const matchesOrigin = originFilter === "all" || (originFilter === "new" ? project.base_robot_id === null : project.base_robot_id !== null);
                return matchesStatus && matchesOrigin;
            });

            return [...result].sort((left, right) => {
                if (projectSort === "name-asc") return left.name.localeCompare(right.name, "pt-BR");
                if (projectSort === "created-desc") return Date.parse(right.created_at || "1970-01-01") - Date.parse(left.created_at || "1970-01-01");
                if (projectSort === "due-asc") {
                    const leftDue = left.due_date ? Date.parse(left.due_date) : Number.POSITIVE_INFINITY;
                    const rightDue = right.due_date ? Date.parse(right.due_date) : Number.POSITIVE_INFINITY;
                    return leftDue - rightDue;
                }
                return Date.parse(right.updated_at || right.created_at || "1970-01-01") - Date.parse(left.updated_at || left.created_at || "1970-01-01");
            });
        }, [filteredProjects, originFilter, projectSort, statusFilter]);

        const visibleProjectIds = useMemo(
            () => new Set(visibleProjects.map((project) => project.id)),
            [visibleProjects]
        );

        const visibleKanbanStages = useMemo(
            () => filteredKanbanStages.map((stage) => ({
                ...stage,
                projects: stage.projects.filter((project) => visibleProjectIds.has(project.id)),
            })),
            [filteredKanbanStages, visibleProjectIds]
        );

        const visibleKanbanProjectCount = useMemo(
            () => visibleKanbanStages.reduce((total, stage) => total + stage.projects.length, 0),
            [visibleKanbanStages]
        );


        // ========================================================
        // NAVEGAÇÃO / MENU / STUDIO
        // ========================================================
        //
        // Os handlers pertencem a useDevelopmentNavigation.
        // ========================================================

        const {
            openProject,
            toggleProjectMenu,
            abrirLixeira,
            voltarProjetos,
            mostrarListaProjetos,
            mostrarKanban,
        } = useDevelopmentNavigation({
            canViewDevelopment,
            canDeleteDevelopment,
            canViewTrash,
            projectMenu,
            setProjectMenu,
            setSearch,
            setViewMode,
            setShowTrash,
            setError,
            loadProjects,
            loadTrash,
            loadKanban,
            closeCreateForm,
        });






    // ========================================================
    // STATUS VISUAL
    // ========================================================
    //
    // Converte o estado técnico do AutomationProject em uma
    // descrição amigável utilizada nos cards da interface.
    //
    // Esta função continua dentro de Development.tsx por enquanto
    // porque ainda está diretamente ligada à apresentação da página.
    // ========================================================

        // ========================================================
        // INTERFACE
        // ========================================================

        return (
            <div className={embedded ? "automation-center__view development-page" : "page-container development-page"}>

                {/* =================================================
                    CABEÇALHO
                ================================================= */}

                {!embedded && <PageHeader eyebrow={t("DESENVOLVIMENTO DE AUTOMAÇÕES")} title={t("Desenvolvimento")} description={t("Crie, teste e publique automações com controle de versão e workflow.")} />}


                {/* =================================================
                    BARRA DE AÇÕES
                ================================================= */}

                {permissionsLoaded && !canViewDevelopment && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Acesso ao desenvolvimento restrito")}
                        message={t("Seu perfil não possui a permissão Development:view.")}
                        hint={t("Solicite a vinculação da permissão ao administrador do Control Room.")}
                    />
                )}

                {(!permissionsLoaded || canViewDevelopment) && (
                <>
                {!showCreateForm && <DevelopmentOverview projects={projects} stages={kanbanStages} />}
                <section className="content-panel">



                    <DevelopmentControls
                        projects={projects}
                        error={error}
                        executionMessage={executionMessage}
                        trashProjects={trashProjects}
                        showCreateForm={showCreateForm}
                        openCreateForm={openCreateForm}
                        openImportDialog={openImportDialog}
                        abrirLixeira={abrirLixeira}
                        voltarProjetos={voltarProjetos}
                        mostrarListaProjetos={mostrarListaProjetos}
                        mostrarKanban={mostrarKanban}
                        viewMode={viewMode}
                        showTrash={showTrash}
                        search={search}
                        setSearch={setSearch}
                        successMessage={successMessage}
                        statusFilter={statusFilter}
                        setStatusFilter={setStatusFilter}
                        originFilter={originFilter}
                        setOriginFilter={setOriginFilter}
                        projectSort={projectSort}
                        setProjectSort={setProjectSort}
                        visibleProjects={visibleProjects}
                        visibleKanbanProjectCount={visibleKanbanProjectCount}
                        canViewTrash={canViewTrash}
                        canCreateDevelopment={canCreateDevelopment}
                    />

                    <DevelopmentCreateSection
                        showCreateForm={showCreateForm}
                        projectOriginMode={projectOriginMode}
                        baseRobotId={baseRobotId}
                        originFolders={originFolders}
                        originRobots={originRobots}
                        selectedOriginFolderId={selectedOriginFolderId}
                        originRobotsError={originRobotsError}
                        newProjectName={newProjectName}
                        newProjectDescription={newProjectDescription}
                        creatingProject={creatingProject}
                        setProjectOriginMode={setProjectOriginMode}
                        setBaseRobotId={setBaseRobotId}
                        setSelectedOriginFolderId={setSelectedOriginFolderId}
                        setNewProjectName={setNewProjectName}
                        setNewProjectDescription={setNewProjectDescription}
                        closeCreateForm={closeCreateForm}
                        createProject={createProject}
                        showTrash={showTrash}
                        canCreateDevelopment={canCreateDevelopment}
                    />

                    <DevelopmentTrashSection
                        trashProjects={trashProjects}
                        loadingTrash={loadingTrash}
                        restoringProjectId={restoringProjectId}
                        permanentlyDeletingProjectId={permanentlyDeletingProjectId}
                        restoreProject={restoreProject}
                        permanentlyDeleteProject={permanentlyDeleteProject}
                        filteredTrashProjects={filteredTrashProjects}
                        showTrash={showTrash}
                        canRestoreDevelopment={canRestoreDevelopment}
                        canPermanentDeleteDevelopment={canPermanentDeleteDevelopment}
                    />

                    <DevelopmentProjectsSection
                        projects={projects}
                        loading={loading}
                        executingProjectId={executingProjectId}
                        openExecutionModal={openExecutionModal}
                        openingIdeProjectId={openingIdeProjectId}
                        openExternalIde={openExternalIde}
                        checkoutStates={checkoutStates}
                        openCheckoutHistory={openCheckoutHistory}
                        showCreateForm={showCreateForm}
                        openProject={openProject}
                        toggleProjectMenu={toggleProjectMenu}
                        viewMode={viewMode}
                        showTrash={showTrash}
                        projectMenu={projectMenu}
                        visibleProjects={visibleProjects}
                        canDeleteDevelopment={canDeleteDevelopment}
                        canExecuteDevelopment={canExecuteDevelopment}
                        canOpenExternalIde={canOpenExternalIde}
                    />

                    <DevelopmentKanbanSection
                        kanbanStages={kanbanStages}
                        loadingKanban={loadingKanban}
                        movingProjectId={movingProjectId}
                        draggedProjectId={draggedProjectId}
                        draggedSourceStageCode={draggedSourceStageCode}
                        dragOverStageId={dragOverStageId}
                        setDragOverStageId={setDragOverStageId}
                        moveProjectToStage={moveProjectToStage}
                        handleKanbanDragStart={handleKanbanDragStart}
                        handleKanbanDragEnd={handleKanbanDragEnd}
                        handleKanbanDrop={handleKanbanDrop}
                        showCreateForm={showCreateForm}
                        openCardDetails={openCardDetails}
                        publishingProjectId={publishingProjectId}
                        openPublishConfirmation={openPublishConfirmation}
                        openProject={openProject}
                        viewMode={viewMode}
                        showTrash={showTrash}
                        search={search}
                        visibleKanbanStages={visibleKanbanStages}
                        canMoveDevelopmentStage={canMoveDevelopmentStage}
                        canPublishDevelopment={canPublishDevelopment}
                    />

                </section>
                </>
                )}


                <DevelopmentModals
                    projects={projects}
                    executingProjectId={executingProjectId}
                    projectToExecute={projectToExecute}
                    executionAgents={executionAgents}
                    selectedExecutionAgentId={selectedExecutionAgentId}
                    loadingExecutionAgents={loadingExecutionAgents}
                    executionError={executionError}
                    changeExecutionAgent={changeExecutionAgent}
                    closeExecutionModal={closeExecutionModal}
                    executeDevelopmentProject={executeDevelopmentProject}
                    checkoutHistoryProject={checkoutHistoryProject}
                    checkoutHistoryEvents={checkoutHistoryEvents}
                    loadingCheckoutHistory={loadingCheckoutHistory}
                    checkoutHistoryError={checkoutHistoryError}
                    closeCheckoutHistory={closeCheckoutHistory}
                    deletingProjectId={deletingProjectId}
                    deleteProject={deleteProject}
                    importDialogOpen={importDialogOpen}
                    selectedImportFile={selectedImportFile}
                    importAnalysis={importAnalysis}
                    importProjectName={importProjectName}
                    importProjectDescription={importProjectDescription}
                    importEntrypointPath={importEntrypointPath}
                    analyzingImport={analyzingImport}
                    confirmingImport={confirmingImport}
                    importError={importError}
                    closeImportDialog={closeImportDialog}
                    changeImportFile={changeImportFile}
                    setImportProjectName={setImportProjectName}
                    setImportProjectDescription={setImportProjectDescription}
                    setImportEntrypointPath={setImportEntrypointPath}
                    analyzeImport={analyzeImport}
                    confirmImport={confirmImport}
                    selectedCardProject={selectedCardProject}
                    cardUsers={cardUsers}
                    cardComments={cardComments}
                    cardFunctionalResponsibleId={cardFunctionalResponsibleId}
                    cardTechnicalResponsibleId={cardTechnicalResponsibleId}
                    cardStartDate={cardStartDate}
                    cardDueDate={cardDueDate}
                    cardEffortHours={cardEffortHours}
                    newCardComment={newCardComment}
                    pendingCommentAttachments={pendingCommentAttachments}
                    loadingCardDetails={loadingCardDetails}
                    savingCardDetails={savingCardDetails}
                    addingCardComment={addingCardComment}
                    uploadingCommentAttachment={uploadingCommentAttachment}
                    cardDetailsError={cardDetailsError}
                    setCardFunctionalResponsibleId={setCardFunctionalResponsibleId}
                    setCardTechnicalResponsibleId={setCardTechnicalResponsibleId}
                    setCardStartDate={setCardStartDate}
                    setCardDueDate={setCardDueDate}
                    setCardEffortHours={setCardEffortHours}
                    setNewCardComment={setNewCardComment}
                    closeCardDetails={closeCardDetails}
                    saveCardDetails={saveCardDetails}
                    addCardComment={addCardComment}
                    uploadCommentAttachment={uploadCommentAttachment}
                    removeCommentAttachment={removeCommentAttachment}
                    projectToPublish={projectToPublish}
                    publishConfirmation={publishConfirmation}
                    publishingProjectId={publishingProjectId}
                    publishError={publishError}
                    releasePreview={releasePreview}
                    loadingRelease={loadingRelease}
                    releaseFolderId={releaseFolderId}
                    newReleaseFolder={newReleaseFolder}
                    releaseRobotName={releaseRobotName}
                    releaseLibraryVersions={releaseLibraryVersions}
                    newReleaseLibraries={newReleaseLibraries}
                    setPublishConfirmation={setPublishConfirmation}
                    setReleaseFolderId={setReleaseFolderId}
                    setNewReleaseFolder={setNewReleaseFolder}
                    setReleaseRobotName={setReleaseRobotName}
                    changeLibraryVersion={changeLibraryVersion}
                    toggleNewLibrary={toggleNewLibrary}
                    changeNewLibraryName={changeNewLibraryName}
                    changeNewLibraryVersion={changeNewLibraryVersion}
                    closePublishConfirmation={closePublishConfirmation}
                    publishProject={publishProject}
                    projectMenu={projectMenu}
                    setProjectMenu={setProjectMenu}
                    canCreateDevelopment={canCreateDevelopment}
                    canDeleteDevelopment={canDeleteDevelopment}
                    canExecuteDevelopment={canExecuteDevelopment}
                    canPublishDevelopment={canPublishDevelopment}
                    canEditDevelopment={canEditDevelopment}
                />

            </div>
        );
    }


    export default Development;
