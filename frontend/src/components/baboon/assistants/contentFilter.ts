// ============================================================
// SAVANNAZ BABOON - AGENTES - FILTRO DE CONTEÚDO
// ============================================================
//
// Termos digitados um por linha. Os limites repetem os do servidor
// (baboon/content_filter.py): o servidor confere de novo ao salvar.
// ============================================================

import type { ContentFilterMask } from "../../../types/baboonAssistants";
import { t } from "../../../i18n/index.ts";

export const FILTER_MAX_TERMS = 200;
export const FILTER_MAX_TERM_CHARS = 80;

export const FILTER_MASK_OPTIONS: { id: ContentFilterMask; name: string }[] = [
    { id: "cpf", name: "CPF" },
    { id: "email", name: "E-mail" },
    { id: "cartao", get name() { return t("Número de cartão"); } },
];

function key(term: string): string {
    return term.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** Uma linha por termo; tira espaços extras, linhas vazias e repetidos. */
export function termsFromText(text: string): string[] {
    const seen = new Set<string>();
    const terms: string[] = [];
    for (const line of text.split(/\r?\n/)) {
        const term = line.split(/\s+/).filter(Boolean).join(" ");
        if (!term || seen.has(key(term))) continue;
        seen.add(key(term));
        terms.push(term);
    }
    return terms;
}

export function termsToText(terms: string[]): string {
    return terms.join("\n");
}

export function termsError(text: string): string {
    const terms = termsFromText(text);
    if (terms.length > FILTER_MAX_TERMS) return t("Use no máximo {FILTER_MAX_TERMS} termos.", { FILTER_MAX_TERMS });
    if (terms.some((term) => term.length > FILTER_MAX_TERM_CHARS)) {
        return t("Cada termo pode ter no máximo {FILTER_MAX_TERM_CHARS} caracteres.", { FILTER_MAX_TERM_CHARS });
    }
    return "";
}

// O que a pessoa digita: termos em texto, um por linha.
export interface ContentFilterDraft {
    blocked: string;
    mask: ContentFilterMask[];
    topic: string;
}

export function contentFilterDraftError(draft: ContentFilterDraft, withTopic: boolean): string {
    return termsError(draft.blocked) || (withTopic ? termsError(draft.topic) : "");
}

export function sameTerms(a: string[], b: string[]): boolean {
    return a.length === b.length && a.every((term, index) => term === b[index]);
}

export function sameMasks(a: ContentFilterMask[], b: ContentFilterMask[]): boolean {
    return a.length === b.length && a.every((mask) => b.includes(mask));
}
