import { type MouseEvent } from "react";
import type { Dispatch, SetStateAction } from "react";
import {
    useNavigate,
} from "react-router-dom";

import type {
    DevelopmentProject,
    DevelopmentViewMode,
    ProjectMenuState,
} from "../../types/development";
import type useDevelopmentData from "./useDevelopmentData";
import type useDevelopmentTrash from "./useDevelopmentTrash";
import type useDevelopmentKanban from "./useDevelopmentKanban";
import type useDevelopmentProjectCreation from "./useDevelopmentProjectCreation";

// ============================================================
// NAVEGAÇÃO DA ÁREA DE DESENVOLVIMENTO
// ============================================================
//
// Abertura do Studio, menu de opções e alternância entre
// Projetos, Kanban e Lixeira. Os estados visuais continuam
// pertencendo à página; o hook recebe os setters e loaders.
// ============================================================

interface UseDevelopmentNavigationOptions {
    canViewDevelopment: boolean;
    canDeleteDevelopment: boolean;
    canViewTrash: boolean;
    projectMenu: ProjectMenuState | null;
    setProjectMenu: Dispatch<SetStateAction<ProjectMenuState | null>>;
    setSearch: Dispatch<SetStateAction<string>>;
    setViewMode: Dispatch<SetStateAction<DevelopmentViewMode>>;
    setShowTrash: Dispatch<SetStateAction<boolean>>;
    setError: ReturnType<typeof useDevelopmentData>["setError"];
    loadProjects: ReturnType<typeof useDevelopmentData>["loadProjects"];
    loadTrash: ReturnType<typeof useDevelopmentTrash>["loadTrash"];
    loadKanban: ReturnType<typeof useDevelopmentKanban>["loadKanban"];
    closeCreateForm: ReturnType<typeof useDevelopmentProjectCreation>["closeCreateForm"];
}

function useDevelopmentNavigation({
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
}: UseDevelopmentNavigationOptions) {

    const navigate = useNavigate();


    // ========================================================
    // ABRIR PROJETO NO SAVANNAZ STUDIO
    // ========================================================

    const openProject = (
        project: DevelopmentProject
    ) => {

        if (!canViewDevelopment) {
            return;
        }

        navigate(
            `/development/${project.id}/studio`,
            {
                state: {
                    projectName: project.name,
                },
            }
        );
    };


    // ========================================================
    // MENU DE OPÇÕES DO PROJETO
    // ========================================================
    //
    // Controla somente a abertura, fechamento e posição
    // do menu pertencente ao projeto.
    //
    // A renderização visual agora pertence ao componente
    // ProjectOptionsMenu.tsx.
    // ========================================================

    const toggleProjectMenu = (
        event: MouseEvent<HTMLButtonElement>,
        projectId: number
    ) => {

        // Evita que o clique nos três pontos seja propagado
        // para outros elementos do card.
        event.stopPropagation();


        // Usuários sem permissão de exclusão não podem
        // abrir o menu de opções.
        if (!canDeleteDevelopment) {
            return;
        }


        // Se o menu do mesmo projeto já estiver aberto,
        // clicar novamente fecha o menu.
        if (
            projectMenu?.projectId ===
            projectId
        ) {

            setProjectMenu(
                null
            );

            return;
        }


        // Posição real do botão de três pontos na viewport.
        const rect =
            event
                .currentTarget
                .getBoundingClientRect();


        // Deve continuar igual à largura utilizada dentro
        // de ProjectOptionsMenu.tsx.
        const menuWidth =
            190;


        // Evita que o menu ultrapasse a lateral direita
        // da janela.
        const left =
            Math.max(
                12,
                Math.min(
                    window.innerWidth -
                        menuWidth -
                        12,

                    rect.right -
                        menuWidth
                )
            );


        // Guarda o projeto e a posição visual do menu.
        setProjectMenu({
            projectId,

            top:
                rect.bottom + 6,

            left,
        });
    };


    // ========================================================
    // ABRIR LIXEIRA
    // ========================================================

    const abrirLixeira = async () => {

        if (!canViewTrash) {
            return;
        }

        // Fecha elementos da visualização principal.
        setProjectMenu(
            null
        );

        // Fecha e limpa qualquer criação que estivesse aberta
        // antes de entrar na Lixeira.
        closeCreateForm();

        // A pesquisa é zerada porque agora estamos entrando
        // em outro conjunto de projetos.
        setSearch("");

        setViewMode(
            "projects"
        );

        setShowTrash(
            true
        );


        // A navegação continua na página.
        //
        // O carregamento dos dados da Lixeira agora é delegado
        // ao hook responsável por esse domínio.
        await loadTrash();
    };


    // ========================================================
    // VOLTAR PARA PROJETOS ATIVOS
    // ========================================================

    const voltarProjetos = async () => {

        setSearch("");

        setError("");

        setViewMode(
            "projects"
        );

        setShowTrash(
            false
        );


        // Atualiza novamente a coleção oficial de projetos ativos.
        //
        // O acesso ao backend pertence agora ao hook
        // useDevelopmentData.
        await loadProjects();
    };


    // ========================================================
    // ALTERNAR VISUALIZAÇÃO
    // ========================================================

    const mostrarListaProjetos = () => {

        setProjectMenu(
            null
        );

        setError("");
        setSearch("");
        setShowTrash(false);

        setViewMode(
            "projects"
        );
    };


    const mostrarKanban = async () => {

        if (!canViewDevelopment) {
            return;
        }

        setProjectMenu(
            null
        );

        setError("");
        setSearch("");
        // O Kanban não mantém formulário de criação aberto.
        closeCreateForm();
        setShowTrash(false);

        setViewMode(
            "kanban"
        );

        // A navegação continua pertencendo à página.
        // O carregamento dos dados pertence ao hook do Workflow.
        await loadKanban();
    };

    return {
        openProject,
        toggleProjectMenu,
        abrirLixeira,
        voltarProjetos,
        mostrarListaProjetos,
        mostrarKanban,
    };
}

export default useDevelopmentNavigation;
