import { parseApiDateTime } from "./dateTime";
import { t } from "../i18n/index.ts";

export interface ConversationGroup<T> {
    key: "today" | "yesterday" | "week" | "older";
    label: string;
    items: T[];
}

const LABELS: { key: ConversationGroup<never>["key"]; label: string }[] = [
    { key: "today", get label() { return t("Hoje"); } },
    { key: "yesterday", get label() { return t("Ontem"); } },
    { key: "week", get label() { return t("Últimos 7 dias"); } },
    { key: "older", get label() { return t("Mais antigas"); } },
];

// Dias de calendário entre a data e hoje, no horário deste navegador.
function daysAgo(date: Date, now: Date): number {
    const day = (value: Date) => Date.UTC(value.getFullYear(), value.getMonth(), value.getDate());
    return Math.round((day(now) - day(date)) / 86_400_000);
}

/** Separa as conversas por período, sem mudar a ordem que veio do servidor. */
export function groupConversations<T extends { updated_at: string | null }>(items: T[], now = new Date()): ConversationGroup<T>[] {
    const byPeriod: Record<ConversationGroup<T>["key"], T[]> = { today: [], yesterday: [], week: [], older: [] };
    for (const item of items) {
        const date = parseApiDateTime(item.updated_at);
        const days = date ? daysAgo(date, now) : Number.POSITIVE_INFINITY;
        byPeriod[days <= 0 ? "today" : days === 1 ? "yesterday" : days <= 7 ? "week" : "older"].push(item);
    }
    return LABELS.map((entry) => ({ ...entry, items: byPeriod[entry.key] })).filter((group) => group.items.length > 0);
}
