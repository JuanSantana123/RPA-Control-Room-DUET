import { createContext } from "react";
import type { LoginFailure } from "../utils/loginError";

export interface AuthUser {
    id: number;
    username: string;
    name: string;
    is_active: number;
    permissions: string[];
}

export interface AuthContextValue {
    user: AuthUser | null;
    loading: boolean;
    can: (permission: string) => boolean;
    login: (username: string, password: string) => Promise<LoginResult>;
    logout: () => Promise<void>;
}

export type LoginResult =
    | { ok: true }
    | { ok: false; failure: LoginFailure };

export const AuthContext = createContext<AuthContextValue | undefined>(
    undefined
);
