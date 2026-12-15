// Assistentes usados por último neste navegador (só ids, sem
// conteúdo de conversa). É estado de interface: a lista real
// vem sempre da API.

const RECENT_KEY = "savannaz.baboon.recentAssistants";
const RECENT_LIMIT = 3;

export function readRecentAssistants(): number[] {
    try {
        const parsed: unknown = JSON.parse(window.localStorage.getItem(RECENT_KEY) ?? "[]");
        return Array.isArray(parsed) ? parsed.filter((value): value is number => Number.isInteger(value)).slice(0, RECENT_LIMIT) : [];
    } catch {
        return [];
    }
}

export function rememberRecentAssistant(id: number): number[] {
    const next = [id, ...readRecentAssistants().filter((value) => value !== id)].slice(0, RECENT_LIMIT);
    try {
        window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch {
        // Sem armazenamento local (modo privado): só não guarda os recentes.
    }
    return next;
}
