// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - FORMATAÇÃO
// ============================================================
//
// Funções puras de texto. Datas da API chegam em UTC sem fuso;
// parseApiDateTime faz a conversão correta.
// ============================================================

import { parseApiDateTime } from "../../../utils/dateTime";

export function formatAssistantDate(value: string | null): string {
    const date = parseApiDateTime(value);
    if (!date) return "—";
    return date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function formatBytes(value: number): string {
    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} KB`;
    return `${(value / (1024 * 1024)).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
}

export const ASSISTANT_AUDIT_EVENT_LABELS: Record<string, string> = {
    "chat.ask": "Pergunta",
    "chat.download": "Download de arquivo",
    "conversation.delete": "Conversa apagada",
    "assistant.publish": "Publicação de assistente",
    "assistant.delete": "Assistente excluído",
    "source.publish": "Nova versão de fonte",
    "source.delete": "Fonte excluída",
    "source.test": "Teste de fonte",
    "source.search_failed": "Falha na busca da fonte",
    "source.tool_failed": "Falha numa função da fonte",
    "source.responder_failed": "Falha na resposta da fonte",
    "folder.create": "Pasta criada",
    "folder.update": "Pasta alterada",
    "folder.delete": "Pasta excluída",
    "source.credential_failed": "Falha ao ler credencial",
    "provider.test": "Teste de provedor",
    "provider.delete": "Provedor excluído",
    "provider.encrypt_failed": "Falha ao proteger chave",
    "provider.decrypt_failed": "Falha ao ler chave",
};

export const ASSISTANT_AUDIT_OUTCOME_LABELS: Record<string, string> = {
    allowed: "Permitido",
    changed: "Alterado",
    denied: "Negado",
    error: "Erro",
};

// Nome curto e único dos dois tipos de fonte, igual em todas as telas.
export const SOURCE_MODE_LABELS = {
    tools: "Ferramentas da IA do Lion",
    responder: "Responde sozinha",
} as const;
