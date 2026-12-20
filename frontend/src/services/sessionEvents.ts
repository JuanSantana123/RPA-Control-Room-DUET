import { t } from "../i18n/index.ts";
/**
 * ============================================================
 * FIM DA SESSÃO DO NAVEGADOR
 * ============================================================
 *
 * O cliente HTTP avisa aqui quando o backend responde 401.
 * O AuthProvider escuta e, se havia alguém logado, volta para
 * a tela de login explicando o motivo.
 *
 * Motivos enviados pelo backend no header X-Savannaz-Session-Ended:
 *
 * - replaced: a pessoa entrou em outro computador;
 * - idle: 30 minutos sem uso;
 * - expired: passou o tempo total da sessão.
 * ============================================================
 */

export const SESSION_ENDED_HEADER = "x-savannaz-session-ended";

export interface SessionEnded {
    reason: string | null;
}

type Listener = (event: SessionEnded) => void;

const listeners = new Set<Listener>();

export function onSessionEnded(listener: Listener): () => void {
    listeners.add(listener);
    return () => {
        listeners.delete(listener);
    };
}

export function emitSessionEnded(event: SessionEnded): void {
    listeners.forEach((listener) => listener(event));
}

const NOTICES: Record<string, string> = {
    get replaced() { return t("Sua sessão foi encerrada porque você entrou em outro computador."); },
    get idle() { return t("Sua sessão expirou por inatividade."); },
    get expired() { return t("Sua sessão expirou. Entre novamente."); },
};

export function sessionEndedNotice(reason: string | null): string {
    return (reason && NOTICES[reason]) || t("Sua sessão terminou. Entre novamente.");
}
