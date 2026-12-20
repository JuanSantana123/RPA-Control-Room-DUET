import type { Locale } from "../i18n/index.ts";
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
    /** Idioma escolhido pela pessoa. Nulo segue o padrão da empresa. */
    locale?: Locale | null;
    default_locale?: Locale;
}

export type AccessStep =
    | "password_change_required"
    | "mfa_enrollment_required"
    | "mfa_required"
    | "email_code_required"
    | "recovery_codes_required";

/** Situação do código enviado por e-mail, como o servidor informou. */
export interface EmailCodeState {
    message: string;
    emailHint: string;
    /** Há um código válido para digitar. */
    emailSent: boolean;
    resendIn: number;
    codeExpiresIn: number;
}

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
    verifyEmailCode: (code: string) => Promise<AccessResult>;
    resendEmailCode: () => Promise<AccessResult>;
    acknowledgeRecoveryCodes: () => Promise<AccessResult>;
    logout: () => Promise<void>;
    /** Troca o idioma da pessoa na hora e guarda. Se não guardar, volta e falha. */
    chooseLocale: (locale: Locale) => Promise<void>;
    /** O padrão da empresa mudou: quem segue o padrão muda junto. */
    applyDefaultLocale: (locale: Locale) => Promise<void>;
}

export type LoginResult =
    | { ok: true; nextStep?: AccessStep; emailCode?: EmailCodeState }
    | { ok: false; failure: LoginFailure };

export type AccessResult =
    | { ok: true; authenticated: true }
    | { ok: true; authenticated: false; nextStep: AccessStep; recoveryCodes?: string[]; emailCode?: EmailCodeState }
    | { ok: false; message: string };

export const AuthContext = createContext<AuthContextValue | undefined>(
    undefined
);
