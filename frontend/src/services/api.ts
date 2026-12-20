import axios, { isAxiosError } from "axios";
import { runtimeConfig } from "../config/runtime";
import { translateServerMessages } from "../i18n/server.ts";
import { emitSessionEnded, SESSION_ENDED_HEADER } from "./sessionEvents";

/**
 * ============================================================
 * CONFIGURAÇÃO DA API
 * ============================================================
 *
 * Define a URL base do nosso backend FastAPI.
 *
 * Durante o desenvolvimento:
 *
 * React/Vite  → http://localhost:5173
 * FastAPI     → http://localhost:9000
 *
 * Todas as chamadas feitas através deste cliente Axios
 * utilizarão esta URL como base.
 * ============================================================
 */
const api = axios.create({
    // Endereço da API do Control Room.
    // Usa automaticamente o mesmo host/IP pelo qual o frontend foi acessado.
    // Ex.:
    // - localhost:5173       -> localhost:9000
    // - 172.25.32.1:5173     -> 172.25.32.1:9000
    baseURL: runtimeConfig.apiBaseUrl,

    // Impede que falhas de rede mantenham formulários indefinidamente
    // no estado de envio. Operações específicas podem sobrescrever esse
    // valor quando possuírem um contrato de longa duração.
    timeout: runtimeConfig.apiTimeoutMs,

    // Permite que o navegador envie os cookies
    // de sessão nas requisições para a API.
    //
    // Sem isso, o cookie HttpOnly criado no login
    // não será enviado pelo Axios nas próximas chamadas.
    withCredentials: true,
    headers: {
        Accept: "application/json",
    },
});

api.interceptors.request.use((config) => {
    const requestId = typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(16).slice(2)}`;

    config.headers.set("X-Client-Request-ID", requestId);
    return config;
});

// Avisa o AuthProvider quando a sessão do navegador não vale mais.
// Só conta o 401 que o backend marca com o motivo (outro computador,
// inatividade ou tempo total) ou o 401 de /auth/me. Outros 401, como
// um desafio de MFA vencido, não derrubam quem está logado.
// O erro continua sendo entregue a quem fez a chamada.
// O servidor escreve em português: com a tela em inglês, só os campos de
// mensagem (detail, message, warnings, notices) trocam de idioma aqui.
api.interceptors.response.use(
    (response) => {
        response.data = translateServerMessages(response.data);
        return response;
    },
    (error) => {
        if (isAxiosError(error) && error.response) {
            error.response.data = translateServerMessages(error.response.data);
        }
        if (isAxiosError(error) && error.response?.status === 401) {
            const reason = error.response.headers?.[SESSION_ENDED_HEADER];
            const url = error.config?.url ?? "";
            if (typeof reason === "string" && reason) {
                emitSessionEnded({ reason });
            } else if (url.split("?")[0]?.endsWith("/auth/me")) {
                emitSessionEnded({ reason: null });
            }
        }
        return Promise.reject(error);
    },
);
 
export default api;
