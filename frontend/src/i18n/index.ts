// Idioma da interface. O texto em português é a própria chave: t("Salvar").
// O inglês fica em ./en, por área, e só é baixado por quem usa.
// Como MessageKey vem do catálogo, texto sem inglês não compila.
import type { Catalog } from "./en/index.ts";

export type Locale = "pt-BR" | "en";
export type LocaleSource = "user" | "default";
export type MessageKey = keyof Catalog;
export type MessageParams = Record<string, string | number | null | undefined>;

export const DEFAULT_LOCALE: Locale = "pt-BR";
const LOCALE_KEY = "savannaz-locale";
const SOURCE_KEY = "savannaz-locale-source";
export const LOCALES: readonly Locale[] = ["pt-BR", "en"];
/** Cada idioma aparece com o nome que tem nele mesmo. */
export const LOCALE_NAMES: Record<Locale, string> = { "pt-BR": "Português", en: "English" };

let locale: Locale = DEFAULT_LOCALE;
let english: Record<string, string> | null = null;
let server: Record<string, string> | null = null;
let request = 0;
const listeners = new Set<() => void>();

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

export const currentLocale = (): Locale => locale;

/** Idioma das datas e dos números. */
export const intlLocale = (): string => locale === "en" ? "en-US" : "pt-BR";

export function subscribeLocale(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function fill(text: string, params?: MessageParams): string {
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (match, name: string) => name in params ? String(params[name] ?? "") : match);
}

/** Texto de tela no idioma atual. Chame ao desenhar, nunca na carga do módulo. */
export function t(key: MessageKey, params?: MessageParams): string {
  return fill(translateKnown(key) ?? key, params);
}

/** Inglês de um texto que só se conhece ao rodar (mensagem do servidor), se houver. */
export function translateKnown(text: string): string | undefined {
  return locale === "en" && english && Object.hasOwn(english, text) ? english[text] : undefined;
}

/** Inglês das mensagens do servidor; quem traduz é ./server.ts. */
export const serverEnglish = (): Record<string, string> | null => locale === "en" ? server : null;

function remember(next: Locale, source: LocaleSource): void {
  try {
    localStorage.setItem(LOCALE_KEY, next);
    localStorage.setItem(SOURCE_KEY, source);
  } catch { /* navegador sem armazenamento: vale só nesta página */ }
}

/** A última escolha feita neste navegador, usada antes de entrar. */
export function rememberedLocale(): { locale: Locale; source: LocaleSource } {
  try {
    const stored = localStorage.getItem(LOCALE_KEY);
    if (isLocale(stored)) return { locale: stored, source: localStorage.getItem(SOURCE_KEY) === "user" ? "user" : "default" };
  } catch { /* sem armazenamento */ }
  return { locale: DEFAULT_LOCALE, source: "default" };
}

/** Troca o idioma na hora. Chamadas antigas que terminem depois são ignoradas. */
export async function setLocale(next: Locale, source: LocaleSource): Promise<void> {
  if (!isLocale(next)) return;
  const mine = ++request;
  if (next === "en" && !english) {
    const [screens, messages] = await Promise.all([import("./en/index.ts"), import("./en/server.ts")]);
    english = screens.default;
    server = messages.default;
  }
  if (mine !== request) return;
  remember(next, source);
  if (typeof document !== "undefined") document.documentElement.lang = next;
  if (next === locale) return;
  locale = next;
  listeners.forEach((listener) => listener());
}
