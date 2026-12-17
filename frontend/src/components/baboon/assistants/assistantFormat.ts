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

// Todos os eventos que a auditoria dos Agentes grava (as chaves não mudam).
export const ASSISTANT_AUDIT_EVENT_LABELS: Record<string, string> = {
    "chat.ask": "Pergunta",
    "chat.action": "Ação do agente",
    "chat.download": "Download de arquivo",
    "conversation.rename": "Conversa renomeada",
    "conversation.delete": "Conversa apagada",
    "assistant.create": "Agente criado",
    "assistant.update": "Agente alterado",
    "assistant.can_act": "\"Pode agir\" alterado",
    "assistant.publish": "Publicação de agente",
    "assistant.unpublish": "Agente despublicado",
    "assistant.restore": "Agente voltou de versão",
    "assistant.delete": "Agente excluído",
    "source.create": "Fonte criada",
    "source.update": "Fonte alterada",
    "source.publish": "Nova versão de fonte",
    "source.delete": "Fonte excluída",
    "source.test": "Teste de fonte",
    "source.search_failed": "Falha na busca da fonte",
    "source.tool_failed": "Falha numa função da fonte",
    "source.responder_failed": "Falha na resposta da fonte",
    "source.credential_failed": "Falha ao ler credencial",
    "folder.create": "Pasta criada",
    "folder.update": "Pasta alterada",
    "folder.delete": "Pasta excluída",
    "provider.create": "Provedor criado",
    "provider.update": "Provedor alterado",
    "provider.test": "Teste de provedor",
    "provider.delete": "Provedor excluído",
    "provider.key_in_url": "Chave no endereço liberada",
    "provider.credential_failed": "Falha ao ler credencial do provedor",
    "provider.encrypt_failed": "Falha ao proteger chave",
    "provider.decrypt_failed": "Falha ao ler chave",
    "settings.update": "Configurações alteradas",
    "settings.ceilings": "Tetos alterados",
    "audit.export": "Auditoria exportada",
};

// Mesmos valores de AuditOutcome na API.
export const ASSISTANT_AUDIT_OUTCOME_LABELS: Record<string, string> = {
    allowed: "Permitido",
    changed: "Alterado",
    approved: "Aprovado",
    denied: "Negado",
    denied_auto: "Negado (sem \"Pode agir\")",
    canceled: "Cancelado",
    expired: "Venceu sem resposta",
    error: "Erro",
};

// Resultados mostrados em vermelho.
export const ASSISTANT_AUDIT_BAD_OUTCOMES = new Set(["error", "denied", "denied_auto", "canceled", "expired"]);

// Nome curto e único dos dois tipos de fonte, igual em todas as telas.
export const SOURCE_MODE_LABELS = {
    tools: "Ferramentas da IA do Lion",
    responder: "Responde sozinha",
} as const;
