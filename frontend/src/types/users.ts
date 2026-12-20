// ============================================================
// SAVANNAZ CORE - USERS - TYPES
// ============================================================
//
// Contratos TypeScript utilizados pela gestão de usuários.
//
// Responsabilidade:
// - representar usuários;
// - representar Roles associadas aos usuários;
// - representar Roles disponíveis no Control Room.
//
// Este módulo NÃO:
// - possui estado React;
// - executa chamadas HTTP;
// - implementa regras de permissão;
// - renderiza interface.
// ============================================================


// ============================================================
// ROLE ASSOCIADA AO USUÁRIO
// ============================================================

/** Segundo passo do login: aplicativo autenticador ou código por e-mail. */
export type SecondFactor = "totp" | "email";

export interface UserRole {
    id: number;
    name: string;
}


// ============================================================
// USUÁRIO
// ============================================================

export interface User {
    id: number;
    username: string;
    name: string;
    is_active: number;
    email?: string | null;
    second_factor?: SecondFactor;
    roles: UserRole[];
}


// ============================================================
// ROLE DISPONÍVEL
// ============================================================

export interface UserAvailableRole {
    id: number;
    name: string;
}