// ============================================================
// CONTEXTO DE AUTENTICAÇÃO
// ============================================================

// Importa recursos do React para criar e controlar
// o contexto de autenticação da aplicação.
import {
    useEffect,
    useRef,
    useState,
} from "react";

// Importa a instância do Axios utilizada pelo Frontend.
import api from "../services/api";
import { AuthContext, type AuthUser } from "./auth-context";
import type { AccessResult, AccessStep, EmailCodeState, LoginResult, MfaSetup } from "./auth-context";
import { classifyLoginError, invalidCredentialsFailure } from "../utils/loginError";
import { onSessionEnded, sessionEndedNotice } from "../services/sessionEvents";
import { useSessionActivity } from "../hooks/auth/useSessionActivity";
import { currentLocale, rememberedLocale, setLocale, t, type Locale } from "../i18n/index.ts";
import { localeApi } from "../services/localeApi";

// ============================================================
// TIPAGEM DO USUÁRIO
// ============================================================

// Representa os dados do usuário autenticado.
// ============================================================
// PROVIDER
// ============================================================

export function AuthProvider({
    children,
}: {
    children: React.ReactNode;
}) {
    // Guarda o usuário autenticado.
    const [user, setUser] = useState<AuthUser | null>(null);

    // Enquanto verificamos a sessão existente,
    // mantemos loading como true.
    const [loading, setLoading] = useState(true);

    // Explica na tela de login por que a sessão anterior terminou
    // (outro computador, inatividade ou tempo total).
    const [sessionNotice, setSessionNotice] = useState("");

    // Leitura síncrona do usuário atual pelo listener de 401,
    // que fica registrado uma única vez.
    const userRef = useRef<AuthUser | null>(null);
    useEffect(() => {
        userRef.current = user;
    }, [user]);

    // Quando qualquer chamada recebe 401 com alguém logado, a sessão
    // terminou no backend: volta para o login e mostra o motivo.
    useEffect(() => onSessionEnded(({ reason }) => {
        if (!userRef.current) return;
        userRef.current = null;
        setUser(null);
        setSessionNotice(sessionEndedNotice(reason));
    }), []);

    // Depois de entrar, quem manda no idioma é o servidor: a escolha da
    // pessoa ou, sem ela, o padrão da empresa.
    const ownLocale = user?.locale;
    const companyLocale = user?.default_locale;
    useEffect(() => {
        const next = ownLocale ?? companyLocale;
        // Sem o arquivo do idioma, a tela segue como está.
        if (next) void setLocale(next, ownLocale ? "user" : "default").catch(() => undefined);
    }, [ownLocale, companyLocale]);

    const chooseLocale = async (next: Locale): Promise<void> => {
        const previous = { locale: currentLocale(), source: rememberedLocale().source };
        await setLocale(next, "user");
        try {
            await localeApi.choose(next);
        } catch (error) {
            await setLocale(previous.locale, previous.source);
            throw error;
        }
        setUser((current) => current && { ...current, locale: next });
    };

    const applyDefaultLocale = async (next: Locale): Promise<void> => {
        // Sem internet para baixar o inglês, o padrão já está salvo e vale na próxima carga.
        if (!ownLocale) await setLocale(next, "default").catch(() => undefined);
        setUser((current) => current && { ...current, default_locale: next });
    };

    // Conta como uso só as ações reais da pessoa.
    useSessionActivity(user !== null);

    const refreshCurrentUser = async (): Promise<boolean> => {
        const response = await api.get("/auth/me");
        if (response.data.status !== "success") return false;
        setSessionNotice("");
        setUser(response.data.user);
        return true;
    };

    const continuation = (status: unknown): AccessStep | undefined => {
        const values: AccessStep[] = [
            "password_change_required",
            "mfa_enrollment_required",
            "mfa_required",
            "email_code_required",
            "recovery_codes_required",
        ];
        return values.find((value) => value === status);
    };

    const emailCodeState = (data: Record<string, unknown>): EmailCodeState | undefined => {
        if ((data.next_step ?? data.status) !== "email_code_required") return undefined;
        return {
            message: typeof data.message === "string" ? data.message : "",
            emailHint: typeof data.email_hint === "string" ? data.email_hint : "",
            emailSent: data.email_sent === true,
            resendIn: typeof data.resend_in === "number" ? data.resend_in : 0,
            codeExpiresIn: typeof data.code_expires_in === "number" ? data.code_expires_in : 0,
        };
    };

    const accessError = (error: unknown): string => {
        const candidate = error as { response?: { data?: { detail?: unknown } } };
        const detail = candidate.response?.data?.detail;
        return typeof detail === "string"
            ? detail
            : t("Não foi possível continuar o acesso. Tente novamente.");
    };

    // ========================================================
    // VERIFICAR SESSÃO
    // ========================================================

    useEffect(() => {
        // Faz uma chamada ao Backend para descobrir
        // se o cookie atual representa uma sessão válida.
        api.get("/auth/me")
            .then((response) => {
                // Se o Backend confirmar a sessão,
                // armazenamos o usuário no contexto.
                if (response.data.status === "success") {
                    setUser(response.data.user);
                }
            })
            .catch(() => {
                // Se a sessão não existir ou estiver inválida,
                // consideramos que não existe usuário autenticado.
                setUser(null);
            })
            .finally(() => {
                // Finaliza a verificação inicial da sessão.
                setLoading(false);
            });
    }, []);

    // ========================================================
    // LOGIN
    // ========================================================

    const login = async (
        username: string,
        password: string
    ): Promise<LoginResult> => {
        try {
            // Envia as credenciais para o Backend.
            //
            // O Backend irá validar a senha, criar a sessão
            // e enviar o cookie HttpOnly.
            const response = await api.post(
                "/auth/login",
                {
                    username,
                    password
                }
            );

            // Verifica se o Backend confirmou o login.
            const nextStep = continuation(response.data.status);
            if (nextStep) {
                return { ok: true, nextStep, emailCode: emailCodeState(response.data) };
            }
            if (response.data.status !== "success") {
                return { ok: false, failure: invalidCredentialsFailure() };
            }

            // Depois que o login foi realizado, consulta
            // novamente o Backend para obter o usuário
            // associado à sessão recém-criada.
            if (await refreshCurrentUser()) {
                return { ok: true };
            }

            return { ok: false, failure: classifyLoginError(new Error(t("Sessão não confirmada"))) };

        } catch (error) {
            // Caso o Backend não esteja disponível
            // ou ocorra algum erro durante o login.
            return { ok: false, failure: classifyLoginError(error) };
        }
    };

    const finishAccess = async (response: { data: Record<string, unknown> }): Promise<AccessResult> => {
        if (response.data.status === "success") {
            if (await refreshCurrentUser()) return { ok: true, authenticated: true };
            return { ok: false, message: t("A sessão foi criada, mas não pôde ser confirmada.") };
        }
        const nextStep = continuation(response.data.next_step ?? response.data.status);
        if (!nextStep) return { ok: false, message: t("O servidor devolveu uma etapa de acesso desconhecida.") };
        return {
            ok: true,
            authenticated: false,
            nextStep,
            recoveryCodes: Array.isArray(response.data.recovery_codes)
                ? response.data.recovery_codes.filter((value): value is string => typeof value === "string")
                : undefined,
            emailCode: emailCodeState(response.data),
        };
    };

    const changeInitialPassword = async (password: string, confirmation: string): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/first-access/password", {
                new_password: password,
                confirmation,
            }));
        } catch (error) {
            const response = (error as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
            if (response?.status === 422 && typeof response.data?.detail !== "string") {
                const issues: unknown[] = Array.isArray(response.data?.detail) ? response.data.detail : [];
                const types = issues.map((issue) => (issue as { type?: string } | null)?.type);
                const message = types.includes("string_too_short")
                    ? t("A senha deve possuir pelo menos 12 caracteres.")
                    : types.includes("string_too_long")
                        ? t("A senha deve possuir no máximo 72 bytes.")
                        : t("Revise os requisitos da nova senha e a confirmação.");
                return { ok: false, message };
            }
            return { ok: false, message: accessError(error) };
        }
    };

    const loadMfaSetup = async (): Promise<MfaSetup> => {
        const response = await api.post("/auth/mfa/setup");
        return {
            secret: String(response.data.secret ?? ""),
            provisioningUri: String(response.data.provisioning_uri ?? ""),
            qrSvg: String(response.data.qr_svg ?? ""),
        };
    };

    const confirmMfaEnrollment = async (code: string): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/mfa/enroll", { code }));
        } catch (error) {
            return { ok: false, message: accessError(error) };
        }
    };

    const verifyMfa = async (code: string): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/mfa/verify", { code }));
        } catch (error) {
            return { ok: false, message: accessError(error) };
        }
    };

    const verifyEmailCode = async (code: string): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/email-code/verify", { code }));
        } catch (error) {
            return { ok: false, message: accessError(error) };
        }
    };

    const resendEmailCode = async (): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/email-code/resend"));
        } catch (error) {
            return { ok: false, message: accessError(error) };
        }
    };

    const acknowledgeRecoveryCodes = async (): Promise<AccessResult> => {
        try {
            return await finishAccess(await api.post("/auth/mfa/recovery/acknowledge", { acknowledged: true }));
        } catch (error) {
            return { ok: false, message: accessError(error) };
        }
    };

    // ========================================================
    // LOGOUT
    // ========================================================

    const logout = async () => {
        try {
            // Solicita ao Backend o encerramento da sessão.
            await api.post("/auth/logout");
        } finally {
            // Remove o usuário do estado do React,
            // independentemente do resultado da API.
            setUser(null);
        }
    };


    // ========================================================
    // VERIFICAÇÃO DE PERMISSÃO
    // ========================================================
    //
    // Centraliza a consulta das permissões efetivas recebidas
    // do Backend.
    //
    // O Frontend utiliza essa função para decidir se elementos
    // visuais devem ou não ser apresentados.
    //
    // A segurança real continua sendo validada pelo Backend.
    // ========================================================

    const can = (
        permission: string
    ): boolean => {

        if (!user) {
            return false;
        }

        return (
            user.permissions ?? []
        ).includes(
            permission
        );
    };

    // ========================================================
    // DISPONIBILIZAÇÃO DO CONTEXTO
    // ========================================================

    return (
        <AuthContext.Provider
            value={{
                user,
                loading,
                sessionNotice,
                login,
                changeInitialPassword,
                loadMfaSetup,
                confirmMfaEnrollment,
                verifyMfa,
                verifyEmailCode,
                resendEmailCode,
                acknowledgeRecoveryCodes,
                logout,
                chooseLocale,
                applyDefaultLocale,
                can,
            }}

        >
            {children}
        </AuthContext.Provider>
    );
}
