// Formulário responsável pela interface de criação de projetos.
//
// Origem, estrutura de Produção e criação efetiva do
// AutomationProject pertencem ao hook
// useDevelopmentProjectCreation.
//
// Development.tsx apenas conecta o formulário à coleção
// oficial de projetos e ao Workflow.
import CreateProjectForm
    from "../projects/CreateProjectForm";

import type {
    CreationController,
} from "./developmentControllers";

interface DevelopmentCreateSectionProps {
    showCreateForm: CreationController["showCreateForm"];
    projectOriginMode: CreationController["projectOriginMode"];
    baseRobotId: CreationController["baseRobotId"];
    originFolders: CreationController["originFolders"];
    originRobots: CreationController["originRobots"];
    selectedOriginFolderId: CreationController["selectedOriginFolderId"];
    originRobotsError: CreationController["originRobotsError"];
    newProjectName: CreationController["newProjectName"];
    newProjectDescription: CreationController["newProjectDescription"];
    creatingProject: CreationController["creatingProject"];
    setProjectOriginMode: CreationController["setProjectOriginMode"];
    setBaseRobotId: CreationController["setBaseRobotId"];
    setSelectedOriginFolderId: CreationController["setSelectedOriginFolderId"];
    setNewProjectName: CreationController["setNewProjectName"];
    setNewProjectDescription: CreationController["setNewProjectDescription"];
    closeCreateForm: CreationController["closeCreateForm"];
    createProject: CreationController["createProject"];
    showTrash: boolean;
    canCreateDevelopment: boolean;
}

function DevelopmentCreateSection({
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
    closeCreateForm,
    createProject,
    showTrash,
    canCreateDevelopment,
}: DevelopmentCreateSectionProps) {

    return (
        <>
            {/* =============================================
                FORMULÁRIO - NOVO PROJETO
            ============================================= */}

            {!showTrash &&
                canCreateDevelopment &&
                showCreateForm && (

                <CreateProjectForm

                    // ====================================================
                    // ORIGEM DO PROJETO
                    // ====================================================

                    originMode={
                        projectOriginMode
                    }

                    baseRobotId={
                        baseRobotId
                    }

                    folders={
                        originFolders
                    }

                    robots={
                        originRobots
                    }

                    selectedFolderId={
                        selectedOriginFolderId
                    }

                    robotsError={
                        originRobotsError
                    }


                    // ====================================================
                    // DADOS DA DEMANDA
                    // ====================================================

                    projectName={
                        newProjectName
                    }

                    projectDescription={
                        newProjectDescription
                    }


                    // ====================================================
                    // ESTADO OPERACIONAL
                    // ====================================================

                    creating={
                        creatingProject
                    }


                    // ====================================================
                    // ALTERAÇÃO DA ORIGEM
                    // ====================================================

                    onOriginModeChange={
                        setProjectOriginMode
                    }

                    onBaseRobotChange={
                        setBaseRobotId
                    }

                    onSelectedFolderChange={
                        setSelectedOriginFolderId
                    }


                    // ====================================================
                    // DADOS DA DEMANDA
                    // ====================================================

                    onProjectNameChange={
                        setNewProjectName
                    }

                    onProjectDescriptionChange={
                        setNewProjectDescription
                    }


                    // ====================================================
                    // CANCELAR
                    // ====================================================
                    // ====================================================

                    // Fecha e limpa integralmente o estado de criação.
                    onCancel={
                        closeCreateForm
                    }


                    // ====================================================
                    // CRIAR
                    // ====================================================
                    //
                    // A criação e a persistência pertencem ao hook
                    // useDevelopmentProjectCreation.
                    // ====================================================

                    onCreate={
                        createProject
                    }
                />
            )}
        </>
    );
}

export default DevelopmentCreateSection;
