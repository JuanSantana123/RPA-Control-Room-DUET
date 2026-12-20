import type { ReadingCeiling } from "../../../types/baboonAssistants";
import { t } from "../../../i18n/index.ts";

// O limite que vale de verdade é o menor entre o campo e o teto da opção.

export interface ReadingLimits<T> {
    base: T;
    attachment: T;
    site: T;
}

function megabytes(text: string): number | null {
    const trimmed = text.trim();
    return /^\d+$/.test(trimmed) && Number(trimmed) > 0 ? Number(trimmed) : null;
}

function lowest(value: number, ceiling: number | null | undefined): number {
    return ceiling ? Math.min(value, ceiling) : value;
}

export function readingCeiling(ceilings: ReadingCeiling[] | undefined, location: string, reader: string): ReadingCeiling | null {
    return ceilings?.find((item) => item.location === location && item.reader === reader) ?? null;
}

export function readingNotice(field: string, ceiling: number | null | undefined, noun: "arquivo" | "página"): string {
    const value = megabytes(field);
    if (value === null || !ceiling || value <= ceiling) return "";
    return noun === "página" ? t("Nesta opção, página acima de {ceiling} MB não será lida.", { ceiling }) : t("Nesta opção, arquivo acima de {ceiling} MB não será lido.", { ceiling });
}

export function effectiveLimits(fields: ReadingLimits<string>, ceiling: ReadingCeiling | null): ReadingLimits<number> | null {
    const base = megabytes(fields.base);
    const attachment = megabytes(fields.attachment);
    const site = megabytes(fields.site);
    if (base === null || attachment === null || site === null) return null;
    return {
        base: lowest(base, ceiling?.file_max_mb),
        attachment: lowest(attachment, ceiling?.file_max_mb),
        site: lowest(site, ceiling?.site_max_mb),
    };
}

export function summarizeLimits(limits: ReadingLimits<number>): string {
    return t("Nesta opção são lidos: arquivo das bases até {base} MB, anexo do chat até {attachment} MB e página de site até {site} MB.", { base: limits.base, attachment: limits.attachment, site: limits.site });
}
