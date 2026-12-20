// ============================================================
// SAVANNAZ CORE - LOGS - EXPORTAÇÃO
// ============================================================
//
// Exporta exatamente os registros exibidos (após todos os
// filtros) em CSV. O conteúdo de log é texto não confiável:
// somente os campos do contrato SystemLog são exportados e
// células que poderiam virar fórmula na planilha são neutralizadas.
// ============================================================

import type { SystemLog } from "../../types/logs";
import { t } from "../../i18n/index.ts";
import { recordedText } from "../../i18n/server.ts";

const COLUMNS: Array<{ key: keyof SystemLog; header: string }> = [
  { key: "timestamp", get header() { return t("Horário (UTC)"); } },
  { key: "level", get header() { return t("Nível"); } },
  { key: "category", get header() { return t("Categoria"); } },
  { key: "component", get header() { return t("Componente"); } },
  { key: "event", get header() { return t("Evento"); } },
  { key: "message", get header() { return t("Mensagem"); } },
  { key: "status", get header() { return t("Status"); } },
  { key: "actor_username", get header() { return t("Usuário"); } },
  { key: "action", get header() { return t("Ação"); } },
  { key: "resource_type", get header() { return t("Tipo de recurso"); } },
  { key: "resource_id", get header() { return t("ID do recurso"); } },
  { key: "resource_name", get header() { return t("Recurso"); } },
  { key: "client_ip", get header() { return t("IP de origem"); } },
  { key: "http_method", get header() { return t("Método HTTP"); } },
  { key: "endpoint", get header() { return t("Endpoint"); } },
  { key: "http_status", get header() { return t("Status HTTP"); } },
  { key: "duration_ms", get header() { return t("Duração (ms)"); } },
  { key: "error_type", get header() { return t("Tipo de erro"); } },
  { key: "error_message", get header() { return t("Erro"); } },
  { key: "request_id", get header() { return t("Request ID"); } },
  { key: "trace_id", get header() { return t("Trace ID"); } },
  { key: "service", get header() { return t("Serviço"); } },
];

// Excel e LibreOffice usam ";" como separador em pt-BR.
const DELIMITER = ";";
const FORMULA_PREFIX = /^[=+\-@\t\r]/;

export function escapeCsvCell(value: unknown): string {
  if (value === null || value === undefined) return "";
  let text = String(value);
  if (FORMULA_PREFIX.test(text)) {
    text = `'${text}`;
  }
  if (/[";\r\n]/.test(text) || text !== text.trim()) {
    text = `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

function cellValue(log: SystemLog, key: keyof SystemLog): unknown {
  return key === "message" || key === "error_message" ? recordedText(log[key]) : log[key];
}

export function buildLogsCsv(logs: SystemLog[]): string {
  const lines = [
    COLUMNS.map((column) => escapeCsvCell(column.header)).join(DELIMITER),
    ...logs.map((log) => COLUMNS.map((column) => escapeCsvCell(cellValue(log, column.key))).join(DELIMITER)),
  ];
  // BOM para o Excel reconhecer UTF-8 e manter a acentuação.
  return `﻿${lines.join("\r\n")}\r\n`;
}

function fileStamp(date: Date) {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}`;
}

export function downloadLogsCsv(logs: SystemLog[], now = new Date()) {
  const blob = new Blob([buildLogsCsv(logs)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `savannaz-logs-${fileStamp(now)}.csv`;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
