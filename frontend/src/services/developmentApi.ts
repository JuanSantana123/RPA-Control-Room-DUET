// ============================================================
// SERVICE - DEVELOPMENT API
// ============================================================
//
// Responsabilidade:
//     Centraliza as chamadas HTTP utilizadas pela área de
//     Desenvolvimento do SAVANNAZ CORE.
//
// Este service utiliza o client Axios global já existente em:
//
//     services/api.ts
//
// Portanto:
//     - NÃO cria uma nova instância Axios;
//     - NÃO gerencia autenticação;
//     - NÃO mantém estado React;
//     - NÃO renderiza interface.
//
// A responsabilidade deste arquivo é somente comunicar a camada
// frontend com os endpoints do FastAPI.
//
// Componentes e hooks devem preferencialmente consumir estas
// funções em vez de conhecer URLs da API diretamente.
// ============================================================

import api from "./api";


import type {
    AutomationTemplate,
    CardComment,
    CardDetailsUpdatePayload,
    CardUser,
    CreateDevelopmentProjectPayload,
    DevelopmentProject,
    DevelopmentStage,
    ExecutionAgent,
    OriginRobot,
    OriginRobotFolder,
    PublishDevelopmentProjectPayload,
    ReleasePreview,
    TemplateLibrarySelection,
    TemplateVersionLibrariesResponse,
} from "../types/development";


// ============================================================
// PROJETOS
// ============================================================

export const getDevelopmentProjects =
    async (): Promise<DevelopmentProject[]> => {

        const response =
            await api.get(
                "/development/projects"
            );


        return response.data?.projects || [];
    };


export const createDevelopmentProject =
    async (
        payload: CreateDevelopmentProjectPayload
    ): Promise<DevelopmentProject> => {

        const response =
            await api.post(
                "/development/projects",
                payload
            );


        return response.data?.project;
    };


export const deleteDevelopmentProject =
    async (
        projectId: number
    ): Promise<void> => {

        await api.delete(
            `/development/projects/${projectId}`
        );
    };


// ============================================================
// ORIGEM - ROBÔS DE PRODUÇÃO
// ============================================================

export const getDevelopmentReleaseRobots =
    async (): Promise<{
        folders: OriginRobotFolder[];
        robots: OriginRobot[];
    }> => {

        const response =
            await api.get(
                "/development/release/robots"
            );


        return {
            folders:
                response.data?.folders || [],

            robots:
                response.data?.robots || [],
        };
    };


// ============================================================
// TEMPLATES DE AUTOMAÇÃO
// ============================================================

export const getAvailableAutomationTemplates =
    async (): Promise<AutomationTemplate[]> => {

        const response =
            await api.get(
                "/templates/available"
            );


        return response.data?.templates || [];
    };


export const getAutomationTemplates =
    async (
        includeInactive: boolean = false
    ): Promise<AutomationTemplate[]> => {

        const response =
            await api.get(
                "/templates",
                {
                    params: {
                        include_inactive:
                            includeInactive,
                    },
                }
            );


        return response.data?.templates || [];
    };


export const createAutomationTemplate =
    async (
        payload: {
            name: string;
            description: string | null;
            file: File;

            // undefined preserva compatibilidade com clientes antigos.
            // [] significa explicitamente "sem Libraries".
            libraries?: TemplateLibrarySelection[];
        }
    ): Promise<AutomationTemplate> => {

        const formData =
            new FormData();

        formData.append(
            "name",
            payload.name
        );

        if (
            payload.description
        ) {
            formData.append(
                "description",
                payload.description
            );
        }

        if (payload.libraries !== undefined) {
            formData.append(
                "libraries",
                JSON.stringify(payload.libraries)
            );
        }


        formData.append(
            "file",
            payload.file
        );


        const response =
            await api.post(
                "/templates",
                formData
            );


        return response.data?.template;
    };


export const publishAutomationTemplateVersion =
    async (
        templateId: number,
        file: File,
        libraries?: TemplateLibrarySelection[]
    ): Promise<AutomationTemplate> => {

        const formData =
            new FormData();

        // Campo ausente = backend herda a composição atual.
        // [] explícito = nova versão sem Libraries.
        if (libraries !== undefined) {
            formData.append(
                "libraries",
                JSON.stringify(libraries)
            );
        }

        formData.append(
            "file",
            file
        );


        const response =
            await api.post(
                `/templates/${templateId}/versions`,
                formData
            );


        return response.data?.template;
    };


export const updateAutomationTemplate =
    async (
        templateId: number,
        payload: {
            name?: string;
            description?: string | null;
            is_active?: boolean;
        }
    ): Promise<AutomationTemplate> => {

        const response =
            await api.patch(
                `/templates/${templateId}`,
                payload
            );


        return response.data?.template;
    };


export const setAutomationTemplateCurrentVersion =
    async (
        templateId: number,
        versionId: number
    ): Promise<AutomationTemplate> => {

        const response =
            await api.post(
                `/templates/${templateId}/versions/${versionId}/set-current`
            );


        return response.data?.template;
    };


export const downloadAutomationTemplateVersion =
    async (
        templateId: number,
        versionId: number
    ): Promise<Blob> => {

        const response =
            await api.get(
                `/templates/${templateId}/versions/${versionId}/download`,
                {
                    responseType:
                        "blob",
                }
            );


        return response.data;
    };


// ============================================================
// LIBRARIES DE UMA VERSÃO DE TEMPLATE
// ============================================================

export const getAutomationTemplateVersionLibraries =
    async (
        templateId: number,
        versionId: number
    ): Promise<TemplateVersionLibrariesResponse> => {

        const response =
            await api.get(
                `/templates/${templateId}/versions/${versionId}/libraries`
            );


        return {
            template_id:
                response.data?.template_id ?? templateId,

            template_version_id:
                response.data?.template_version_id ?? versionId,

            template_version:
                response.data?.template_version ?? 0,

            is_current:
                Boolean(response.data?.is_current),

            total:
                Number(response.data?.total ?? 0),

            libraries:
                response.data?.libraries || [],
        };
    };


// ============================================================
// WORKFLOW / KANBAN
// ============================================================

export const getDevelopmentWorkflow =
    async (): Promise<DevelopmentStage[]> => {

        const response =
            await api.get(
                "/development/workflow/board"
            );


        return response.data?.stages || [];
    };


export const moveDevelopmentProjectToStage =
    async (
        projectId: number,
        targetStageId: number
    ): Promise<DevelopmentProject> => {

        const response =
            await api.patch(
                `/development/projects/${projectId}/stage`,
                {
                    target_stage_id:
                        targetStageId,
                }
            );


        return response.data?.project;
    };


// ============================================================
// EXECUÇÃO
// ============================================================

export const getDevelopmentExecutionAgents =
    async (): Promise<ExecutionAgent[]> => {

        const response =
            await api.get(
                "/agents/execution/available-agents"
            );


        return response.data?.agents || [];
    };


export const runDevelopmentProject =
    async (
        projectId: number,
        agentId: string
    ) => {

        const response =
            await api.post(
                `/development/projects/${projectId}/execution/run`,
                {
                    agent_id:
                        agentId,
                }
            );


        return response.data;
    };


// ============================================================
// LIXEIRA
// ============================================================

export const getDevelopmentTrash =
    async (): Promise<DevelopmentProject[]> => {

        const response =
            await api.get(
                "/development/projects/trash"
            );


        return response.data?.projects || [];
    };


export const restoreDevelopmentProject =
    async (
        projectId: number
    ): Promise<DevelopmentProject> => {

        const response =
            await api.post(
                `/development/projects/${projectId}/restore`
            );


        return response.data?.project;
    };


export const permanentlyDeleteDevelopmentProject =
    async (
        projectId: number
    ): Promise<void> => {

        await api.delete(
            `/development/projects/${projectId}/permanent`
        );
    };


// ============================================================
// DETALHES DO CARD - USUÁRIOS
// ============================================================

export const getDevelopmentCardUsers =
    async (): Promise<CardUser[]> => {

        const response =
            await api.get(
                "/development/card-users"
            );


        return response.data?.users || [];
    };


// ============================================================
// DETALHES DO CARD - PLANEJAMENTO
// ============================================================

export const updateDevelopmentCardDetails =
    async (
        projectId: number,
        payload: CardDetailsUpdatePayload
    ): Promise<DevelopmentProject> => {

        const response =
            await api.patch(
                `/development/projects/${projectId}/card-details`,
                payload
            );


        return response.data?.project;
    };


// ============================================================
// DETALHES DO CARD - COMENTÁRIOS
// ============================================================

export const getDevelopmentProjectComments =
    async (
        projectId: number
    ): Promise<CardComment[]> => {

        const response =
            await api.get(
                `/development/projects/${projectId}/comments`
            );


        return response.data?.comments || [];
    };


export const addDevelopmentProjectComment =
    async (
        projectId: number,
        content: string
    ): Promise<CardComment> => {

        const response =
            await api.post(
                `/development/projects/${projectId}/comments`,
                {
                    content,
                }
            );


        return response.data?.comment;
    };


// ============================================================
// RELEASE - PRÉVIA
// ============================================================

export const getDevelopmentReleasePreview =
    async (
        projectId: number
    ): Promise<ReleasePreview> => {

        const response =
            await api.get(
                `/development/projects/${projectId}/release/preview`
            );


        return response.data;
    };


// ============================================================
// RELEASE - PUBLICAÇÃO
// ============================================================

export const publishDevelopmentProject =
    async (
        projectId: number,
        payload: PublishDevelopmentProjectPayload
    ) => {

        const response =
            await api.post(
                `/development/projects/${projectId}/publish`,
                payload
            );


        return response.data;
    };