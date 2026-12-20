import { t } from "../../../i18n/index.ts";
// Texto do molde (JSON) nos diálogos de provedor e de banco de
// vetores: formata, confere tamanho e formato antes de enviar. O
// servidor valida o conteúdo do molde de novo.

export const TEMPLATE_MAX_BYTES = 256 * 1024;
// O servidor recebe sempre a mesma palavra; a pessoa digita a do idioma dela.
export const KEY_IN_URL_CONFIRMATION = "CHAVE NO ENDEREÇO";
export const keyInUrlWord = () => t("CHAVE NO ENDEREÇO");

export type TemplateObject = Record<string, unknown>;

export function formatTemplate(template: TemplateObject | null | undefined): string {
    return template ? JSON.stringify(template, null, 2) : "";
}

export function parseTemplate(text: string): { template: TemplateObject | null; error: string } {
    if (!text.trim()) return { template: null, error: "" };
    if (new TextEncoder().encode(text).length > TEMPLATE_MAX_BYTES) {
        return { template: null, error: t("O molde passa de 256 KB.") };
    }
    try {
        const parsed: unknown = JSON.parse(text);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            return { template: null, error: t("O molde precisa ser um objeto JSON: { ... }.") };
        }
        return { template: parsed as TemplateObject, error: "" };
    } catch {
        return { template: null, error: t("O molde não é um JSON válido. Confira vírgulas, aspas e chaves.") };
    }
}
