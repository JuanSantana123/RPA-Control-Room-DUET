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

    /** Senha inicial ainda não trocada; "expired" quando já venceu. */
    first_access?: "pending" | "expired" | null;
    roles: UserRole[];
}


// ============================================================
// ROLE DISPONÍVEL
// ============================================================

export interface UserAvailableRole {
    id: number;
    name: string;
}

// ============================================================
// SENHA INICIAL
// ============================================================

/** Só "shown" traz a senha, e uma única vez. */
export type InitialPasswordResult =
    | { delivery: "email_sent" | "email_failed"; email_hint: string; expires_in_minutes: number }
    | { delivery: "shown"; password: string; expires_in_minutes: number };
