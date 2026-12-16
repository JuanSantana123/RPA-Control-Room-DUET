// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - API
// ============================================================
//
// Chamadas HTTP de /variables pelo cliente compartilhado
// (sessão e X-Client-Request-ID).
// ============================================================

import api from "./api";
import type {
    GlobalVariable,
    GlobalVariableCreateRequest,
    GlobalVariableDeleteRequest,
    GlobalVariableDeleteResponse,
    GlobalVariableEvent,
    GlobalVariableHistoryResponse,
    GlobalVariableMutationResponse,
    GlobalVariableRevealResponse,
    GlobalVariablesResponse,
    GlobalVariableUpdateRequest,
} from "../types/variables";

const BASE = "/variables";

export const variablesApi = {
    async list(signal?: AbortSignal): Promise<GlobalVariable[]> {
        const response = await api.get<GlobalVariablesResponse>(`${BASE}`, { signal });
        return response.data.variables;
    },

    async create(payload: GlobalVariableCreateRequest): Promise<GlobalVariable> {
        const response = await api.post<GlobalVariableMutationResponse>(`${BASE}`, payload);
        return response.data.variable;
    },

    async update(id: number, payload: GlobalVariableUpdateRequest): Promise<GlobalVariable> {
        const response = await api.put<GlobalVariableMutationResponse>(`${BASE}/${id}`, payload);
        return response.data.variable;
    },

    async remove(id: number, payload: GlobalVariableDeleteRequest): Promise<string> {
        const response = await api.delete<GlobalVariableDeleteResponse>(`${BASE}/${id}`, { data: payload });
        return response.data.deleted_name;
    },

    /** Valor de variável escondida; o Lion registra quem viu. */
    async reveal(id: number): Promise<string> {
        const response = await api.post<GlobalVariableRevealResponse>(`${BASE}/${id}/reveal`);
        return response.data.value;
    },

    async history(id: number, signal?: AbortSignal): Promise<GlobalVariableEvent[]> {
        const response = await api.get<GlobalVariableHistoryResponse>(`${BASE}/${id}/history`, { signal });
        return response.data.events;
    },
};
