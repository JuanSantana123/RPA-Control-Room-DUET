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

const COLUMNS: Array<{ key: keyof SystemLog; header: string }> = [
  { key: "timestamp", header: "Horário (UTC)" },
  { key: "level", header: "Nível" },
  { key: "category", header: "Categoria" },
  { key: "component", header: "Componente" },
  { key: "event", header: "Evento" },
  { key: "message", header: "Mensagem" },
  { key: "status", header: "Status" },
  { key: "actor_username", header: "Usuário" },
  { key: "action", header: "Ação" },
  { key: "resource_type", header: "Tipo de recurso" },
  { key: "resource_id", header: "ID do recurso" },
  { key: "resource_name", header: "Recurso" },
  { key: "client_ip", header: "IP de origem" },
  { key: "http_method", header: "Método HTTP" },
  { key: "endpoint", header: "Endpoint" },
  { key: "http_status", header: "Status HTTP" },
  { key: "duration_ms", header: "Duração (ms)" },
  { key: "error_type", header: "Tipo de erro" },
  { key: "error_message", header: "Erro" },
  { key: "request_id", header: "Request ID" },
  { key: "trace_id", header: "Trace ID" },
  { key: "service", header: "Serviço" },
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

export function buildLogsCsv(logs: SystemLog[]): string {
  const lines = [
    COLUMNS.map((column) => escapeCsvCell(column.header)).join(DELIMITER),
    ...logs.map((log) => COLUMNS.map((column) => escapeCsvCell(log[column.key])).join(DELIMITER)),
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
