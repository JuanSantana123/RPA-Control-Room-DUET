// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - TIPOS
// ============================================================
//
// Espelho de schemas/variables.py. O teste
// tests/test_global_variables_frontend_contract.py compara os
// campos destas interfaces com os modelos do backend.
// ============================================================

export interface GlobalVariableUsage {
    robot_id: number;
    robot_name: string;
    versions: number[];
}

export interface GlobalVariable {
    id: number;
    name: string;
    /** null quando hidden: o valor só vem por variablesApi.reveal. */
    value: string | null;
    hidden: boolean;
    comment: string;
    created_at: string;
    created_by_username: string | null;
    updated_at: string;
    updated_by_username: string | null;
    used_by: GlobalVariableUsage[];
}

export interface GlobalVariablesResponse {
    status: "success";
    variables: GlobalVariable[];
}

export interface GlobalVariableMutationResponse {
    status: "success";
    variable: GlobalVariable;
}

export interface GlobalVariableDeleteResponse {
    status: "success";
    deleted_name: string;
}

export interface GlobalVariableCreateRequest {
    name: string;
    value: string;
    comment: string;
    hidden: boolean;
}

/** value/hidden ausentes mantêm o que está gravado. */
export interface GlobalVariableUpdateRequest {
    value?: string;
    comment: string;
    hidden?: boolean;
}

export interface GlobalVariableRevealResponse {
    status: "success";
    name: string;
    value: string;
}

export interface GlobalVariableDeleteRequest {
    confirm_name: string;
}

export type GlobalVariableAction = "created" | "updated" | "deleted" | "revealed";

export interface GlobalVariableEvent {
    action: GlobalVariableAction;
    /** true: old_value/new_value vêm null, o valor estava escondido. */
    hidden: boolean;
    old_value: string | null;
    new_value: string | null;
    old_comment: string | null;
    new_comment: string | null;
    username: string | null;
    created_at: string;
}

export interface GlobalVariableHistoryResponse {
    status: "success";
    events: GlobalVariableEvent[];
}

// Limites de variables/rules.py, para avisar antes de enviar.
export const VARIABLE_NAME_MAX_LENGTH = 64;
export const VARIABLE_VALUE_MAX_LENGTH = 4000;
export const VARIABLE_COMMENT_MAX_LENGTH = 500;
export const VARIABLE_NAME_PATTERN = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
