// Mensagens do servidor. O servidor fala português; com a tela em inglês, o
// texto conhecido é trocado aqui. Nomes e números passam como vieram, e texto
// desconhecido fica em português.
import { currentLocale, serverEnglish, translateKnown } from "./index.ts";

interface Pattern {
  expression: RegExp;
  /** Maior pedaço fixo: descarta a maioria dos padrões sem rodar a expressão. */
  hint: string;
  weight: number;
  english: string;
  names: string[];
  /** Partes entre aspas são nomes: nunca traduzir. */
  quoted: boolean[];
}

const MARK = /\{(\d+|detalhe|numero)\}/g;
const SENTENCE = /(?<=[.!?])\s+(?=[A-ZÀ-Ý"“])/;
const REST = "resto";
const MAX_DEPTH = 3;
/** Padrão com pouco texto fixo casaria com frase do robô. */
const MIN_RECORDED_WEIGHT = 12;
const MAX_REMEMBERED = 2_000;

let patterns: Pattern[] | null = null;
let source: Record<string, string> | null = null;
const remembered = new Map<string, string>();

const escape = (text: string): string => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function compile(key: string, english: string): Pattern | null {
  const names: string[] = [];
  const quoted: boolean[] = [];
  const fixed: string[] = [];
  let body = "";
  let last = 0;
  for (const match of key.matchAll(MARK)) {
    const literal = key.slice(last, match.index);
    last = match.index + match[0].length;
    fixed.push(literal);
    body += `${escape(literal)}([\\s\\S]+?)`;
    names.push(match[1] ?? "");
    quoted.push(/["'`“]$/.test(literal) && /^["'`”]/.test(key.slice(last)));
  }
  const tail = key.slice(last);
  fixed.push(tail);
  body += escape(tail);
  let result = english;
  // "Variáveis não encontradas: " vem antes de uma lista; " (sem mudança)", depois de algo.
  if (/[\s:]$/.test(key)) {
    body += "([\\s\\S]+)";
    names.push(REST);
    quoted.push(false);
    result += `{${REST}}`;
  } else if (/^\s/.test(key)) {
    body = `([\\s\\S]+?)${body}`;
    names.unshift(REST);
    quoted.unshift(false);
    result = `{${REST}}${result}`;
  }
  if (!names.length) return null;
  // A parte vazia também existe: "Máquina liberada.{0}" chega sem complemento.
  body = body.replace(/\(\[\\s\\S\]\+\?\)$/, "([\\s\\S]*?)");
  return {
    expression: new RegExp(`^${body}$`),
    hint: fixed.reduce((longest, item) => item.length > longest.length ? item : longest, ""),
    weight: fixed.join("").length,
    english: result,
    names,
    quoted,
  };
}

function allPatterns(catalog: Record<string, string>): Pattern[] {
  if (!patterns || source !== catalog) {
    source = catalog;
    remembered.clear();
    patterns = Object.entries(catalog)
      .map(([key, english]) => compile(key, english))
      .filter((item): item is Pattern => item !== null)
      .sort((a, b) => b.weight - a.weight);
  }
  return patterns;
}

function apply(pattern: Pattern, parts: string[], depth: number): string {
  const values = new Map(pattern.names.map((name, index) => {
    const part = parts[index] ?? "";
    return [name, pattern.quoted[index] ? part : translate(part, depth + 1) ?? part];
  }));
  return pattern.english.replace(/\{(\w+)\}/g, (mark, name: string) => values.get(name) ?? mark);
}

/** O texto em inglês, ou undefined quando nada dele é conhecido. */
function translate(text: string, depth: number): string | undefined {
  const catalog = serverEnglish();
  if (!catalog || depth > MAX_DEPTH || !text.trim()) return undefined;
  if (Object.hasOwn(catalog, text)) return catalog[text];
  if (depth === 0) {
    const screen = translateKnown(text);
    if (screen !== undefined) return screen;
  }

  let loose: string | undefined;
  for (const pattern of allPatterns(catalog)) {
    if (!text.includes(pattern.hint)) continue;
    const match = pattern.expression.exec(text);
    if (!match) continue;
    const parts = match.slice(1);
    const translated = apply(pattern, parts, depth);
    // Parte com outra frase dentro: talvez sejam mensagens juntadas.
    if (!parts.some((part) => SENTENCE.test(part))) return translated;
    loose ??= translated;
  }

  const sentences = text.split(SENTENCE);
  if (sentences.length > 1) {
    const english = sentences.map((sentence) => translate(sentence, depth + 1));
    if (english.every((item) => item !== undefined)) return english.join(" ");
    if (loose === undefined && english.some((item) => item !== undefined)) {
      return english.map((item, index) => item ?? sentences[index]).join(" ");
    }
  }
  return loose;
}

/** Mensagem do servidor no idioma da tela. Nunca use em log de robô nem em texto escrito por pessoa. */
export function serverText(text: string): string;
export function serverText(text: string | null | undefined): string | null | undefined;
export function serverText(text: string | null | undefined): string | null | undefined {
  if (!text || currentLocale() !== "en") return text;
  const known = remembered.get(text);
  if (known !== undefined) return known;
  const translated = translate(text, 0) ?? text;
  if (remembered.size >= MAX_REMEMBERED) remembered.clear();
  remembered.set(text, translated);
  return translated;
}

/**
 * Texto guardado que pode ter vindo do robô (erro de execução, registro).
 * Só muda quando é inteiro uma mensagem do servidor; nunca traduz um pedaço.
 */
export function recordedText(text: string): string;
export function recordedText(text: string | null | undefined): string | null | undefined;
export function recordedText(text: string | null | undefined): string | null | undefined {
  const catalog = currentLocale() === "en" ? serverEnglish() : undefined;
  if (!text || !catalog) return text;
  if (Object.hasOwn(catalog, text)) return catalog[text];
  if (text.includes("\n")) return text;
  for (const pattern of allPatterns(catalog)) {
    if (pattern.weight < MIN_RECORDED_WEIGHT) break;
    if (!text.includes(pattern.hint)) continue;
    const parts = pattern.expression.exec(text)?.slice(1);
    if (parts && !parts.some((part) => SENTENCE.test(part))) return apply(pattern, parts, 0);
  }
  return text;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && Object.getPrototypeOf(value) === Object.prototype;

const textOrSame = (value: unknown): unknown => typeof value === "string" ? serverText(value) : value;
const textsOrSame = (value: unknown): unknown => Array.isArray(value) ? value.map(textOrSame) : value;

/** "Value error, …" é como a validação do servidor embrulha a nossa mensagem. */
function validationItem(item: unknown): unknown {
  if (!isRecord(item) || typeof item.msg !== "string") return textOrSame(item);
  const [, wrapper, message] = /^(Value error, )?([\s\S]*)$/.exec(item.msg) ?? [];
  return { ...item, msg: `${wrapper ?? ""}${serverText(message ?? "")}` };
}

function translateDetail(detail: unknown): unknown {
  if (Array.isArray(detail)) return detail.map(validationItem);
  if (isRecord(detail)) return "message" in detail ? { ...detail, message: textOrSame(detail.message) } : detail;
  return textOrSame(detail);
}

/** Troca só os campos de mensagem da resposta; os dados passam como vieram. */
export function translateServerMessages<T>(data: T): T {
  if (currentLocale() !== "en" || !isRecord(data)) return data;
  const next: Record<string, unknown> = { ...data };
  if ("detail" in next) next.detail = translateDetail(next.detail);
  if ("message" in next) next.message = textOrSame(next.message);
  if ("warnings" in next) next.warnings = textsOrSame(next.warnings);
  if ("notices" in next) next.notices = textsOrSame(next.notices);
  return next as T;
}
