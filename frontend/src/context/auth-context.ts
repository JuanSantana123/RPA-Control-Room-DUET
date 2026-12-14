import { createContext } from "react";
import type { LoginFailure } from "../utils/loginError";

export interface AuthUser {
    id: number;
    username: string;
    name: string;
    is_active: number;
    permissions: string[];
    must_change_password?: boolean;
    mfa_required?: boolean;
    mfa_enabled?: boolean;
}

export type AccessStep =
    | "password_change_required"
    | "mfa_enrollment_required"
    | "mfa_required"
    | "recovery_codes_required";

export interface MfaSetup {
    secret: string;
    provisioningUri: string;
    qrSvg: string;
}

export interface AuthContextValue {
    user: AuthUser | null;
    loading: boolean;
    // Motivo do fim da última sessão, mostrado na tela de login.
    sessionNotice: string;
    can: (permission: string) => boolean;
    login: (username: string, password: string) => Promise<LoginResult>;
    changeInitialPassword: (password: string, confirmation: string) => Promise<AccessResult>;
    loadMfaSetup: () => Promise<MfaSetup>;
    confirmMfaEnrollment: (code: string) => Promise<AccessResult>;
    verifyMfa: (code: string) => Promise<AccessResult>;
    acknowledgeRecoveryCodes: () => Promise<AccessResult>;
    logout: () => Promise<void>;
}

export type LoginResult =
    | { ok: true; nextStep?: AccessStep }
    | { ok: false; failure: LoginFailure };

export type AccessResult =
    | { ok: true; authenticated: true }
    | { ok: true; authenticated: false; nextStep: AccessStep; recoveryCodes?: string[] }
    | { ok: false; message: string };

export const AuthContext = createContext<AuthContextValue | undefined>(
    undefined
);
