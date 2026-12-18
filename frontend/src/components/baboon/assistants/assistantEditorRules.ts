// ============================================================
// SAVANNAZ BABOON - AGENTES - REGRAS DOS FORMULÁRIOS
// ============================================================
//
// Funções puras usadas pelo formulário de antes (7 passos) e
// pelo editor novo (7 seções). O servidor confere tudo de novo.
// ============================================================

import type { AiDeviceOption, SourceItem } from "../../../types/baboonAssistants";

export const CAN_ACT_CONFIRMATION = "PODE AGIR";
export const DATA_WARNING = "O Lion não controla para onde o código da fonte envia os dados; isso é responsabilidade da TI que publicou a fonte.";

export function sourceAnswersAlone(source: SourceItem | undefined): boolean {
    return source?.current_version?.mode === "responder";
}

export const AI_ROLE_LABELS: Record<AiDeviceOption["workload_role"], string> = {
    ai: "Função IA",
    rpa_ai: "Função RPA e IA",
};

// Campo opcional de número: vazio = usa a aba Configurações.
export function optionalNumber(text: string): number | null {
    const trimmed = text.trim();
    return trimmed ? Number(trimmed) : null;
}

export function optionalNumberError(text: string, min: number, max?: number): string {
    const trimmed = text.trim();
    if (!trimmed) return "";
    const value = Number(trimmed);
    if (max !== undefined) {
        return /^\d+$/.test(trimmed) && value >= min && value <= max ? "" : `Use um número inteiro de ${min} a ${max}, ou deixe vazio.`;
    }
    return /^\d+$/.test(trimmed) && value >= min ? "" : `Use um número inteiro a partir de ${min}, ou deixe vazio.`;
}

// Memória: turnos (pergunta e resposta) que voltam para a IA. Os
// mesmos limites do servidor; vazio usa o padrão do Lion.
export const MEMORY_TURNS_MAX = 50;
export const MEMORY_TURNS_DEFAULT = 5;

// Perguntas prontas: botões no começo da conversa. Os mesmos limites
// do servidor; linhas vazias e repetidas não vão.
export const STARTER_PROMPTS_MAX = 10;
export const STARTER_PROMPT_MAX_CHARS = 200;

export function starterPromptsPayload(prompts: string[]): string[] {
    const seen = new Set<string>();
    const result: string[] = [];
    for (const prompt of prompts) {
        const text = prompt.trim();
        if (!text || seen.has(text)) continue;
        seen.add(text);
        result.push(text);
    }
    return result;
}

export function starterPromptsError(prompts: string[]): string {
    if (prompts.some((prompt) => prompt.trim().length > STARTER_PROMPT_MAX_CHARS)) {
        return `Cada pergunta pronta pode ter até ${STARTER_PROMPT_MAX_CHARS} caracteres.`;
    }
    if (starterPromptsPayload(prompts).length > STARTER_PROMPTS_MAX) return `Use no máximo ${STARTER_PROMPTS_MAX} perguntas prontas.`;
    return "";
}

// Criatividade: vazio = o provedor decide; senão 0 a 2 (aceita vírgula).
export const CREATIVITY_MIN = 0;
export const CREATIVITY_MAX = 2;

export function parseCreativity(text: string): { value: number | null; error: string } {
    const trimmed = text.trim().replace(",", ".");
    if (!trimmed) return { value: null, error: "" };
    const value = Number(trimmed);
    if (!/^\d+(\.\d+)?$/.test(trimmed) || !Number.isFinite(value) || value < CREATIVITY_MIN || value > CREATIVITY_MAX) {
        return { value: null, error: `Use um número de ${CREATIVITY_MIN} a ${CREATIVITY_MAX}, ou deixe vazio.` };
    }
    return { value, error: "" };
}

// Esquema da saída em JSON: precisa ser um objeto com "type": "object".
// A conferência completa do JSON Schema é feita pelo servidor.
export const OUTPUT_SCHEMA_MAX_BYTES = 16 * 1024;

export function parseOutputSchema(text: string): { value: Record<string, unknown> | null; error: string } {
    const trimmed = text.trim();
    if (!trimmed) return { value: null, error: "" };
    if (new TextEncoder().encode(trimmed).length > OUTPUT_SCHEMA_MAX_BYTES) {
        return { value: null, error: "Use no máximo 16 KB." };
    }
    let parsed: unknown;
    try {
        parsed = JSON.parse(trimmed);
    } catch {
        return { value: null, error: "JSON inválido. Confira vírgulas, aspas e chaves." };
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { value: null, error: "Informe um objeto JSON, entre { }." };
    }
    if ((parsed as Record<string, unknown>).type !== "object") {
        return { value: null, error: 'A resposta precisa ser um objeto: use "type": "object".' };
    }
    return { value: parsed as Record<string, unknown>, error: "" };
}

export function formatOutputSchema(schema: Record<string, unknown> | null | undefined): string {
    return schema ? JSON.stringify(schema, null, 2) : "";
}

// Proteções: vazio ou igual ao padrão = usa o padrão (vai null).
export const GUARDRAILS_MAX_CHARS = 8000;

export function guardrailsPayload(text: string, defaultText: string): string | null {
    const trimmed = text.trim();
    if (!trimmed || trimmed === defaultText.trim()) return null;
    return trimmed;
}
