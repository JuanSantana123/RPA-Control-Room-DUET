// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - FORMATAÇÃO
// ============================================================
//
// Funções puras de texto. Datas da API chegam em UTC sem fuso;
// parseApiDateTime faz a conversão correta.
// ============================================================

import type { AssistantRunStatus, AssistantRunStepKind, AssistantRunStepStatus } from "../../../types/baboonAssistants";
import { parseApiDateTime } from "../../../utils/dateTime";
import { intlLocale } from "../../../i18n/index.ts";

export function formatAssistantDate(value: string | null): string {
    const date = parseApiDateTime(value);
    if (!date) return "—";
    return date.toLocaleString(intlLocale(), { dateStyle: "short", timeStyle: "short" });
}

export function formatBytes(value: number): string {
    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toLocaleString(intlLocale(), { maximumFractionDigits: 1 })} KB`;
    return `${(value / (1024 * 1024)).toLocaleString(intlLocale(), { maximumFractionDigits: 1 })} MB`;
}

// Todos os eventos que a auditoria dos Agentes grava (as chaves não mudam).
export const ASSISTANT_AUDIT_EVENT_LABELS: Record<string, string> = {
    "chat.ask": "Pergunta",
    "chat.action": "Ação do agente",
    "chat.download": "Download de arquivo",
    "chat.action_expire_failed": "Falha ao vencer ação pendente",
    "chat.session_close_failed": "Falha ao encerrar sessão do provedor",
    "chat.cancel": "Pergunta cancelada",
    "chat.fallback": "Reserva usada",
    "chat.fallback_skipped": "Provedor reserva pulado",
    "chat.memory_summary_failed": "Falha ao resumir a conversa",
    "chat.attachment.upload": "Anexo enviado",
    "chat.attachment.download": "Anexo baixado",
    "chat.attachment.incorporate": "Anexo incorporado à base",
    "conversation.rename": "Conversa renomeada",
    "conversation.delete": "Conversa apagada",
    "assistant.create": "Agente criado",
    "assistant.update": "Agente alterado",
    "assistant.can_act": "\"Pode agir\" alterado",
    "assistant.publish": "Publicação de agente",
    "assistant.unpublish": "Agente despublicado",
    "assistant.publish_pending": "Publicação esperando máquinas",
    "assistant.publish_ready": "Versão entrou no ar",
    "assistant.publish_cancel": "Publicação em espera cancelada",
    "assistant.device_add": "Máquina de IA adicionada",
    "assistant.device_remove": "Máquina de IA tirada",
    "assistant.device_retry": "Novo preparo de máquina pedido",
    "assistant.device_failed": "Máquina de IA não ficou pronta",
    "assistant.restore": "Agente voltou de versão",
    "assistant.delete": "Agente excluído",
    "assistant.duplicate": "Agente duplicado",
    "assistant.guardrails": "Proteções alteradas",
    "assistant.content_filter": "Filtro do agente alterado",
    "chat.filter": "Filtro de conteúdo",
    "source.create": "Fonte criada",
    "source.update": "Fonte alterada",
    "source.publish": "Nova versão de fonte",
    "source.delete": "Fonte excluída",
    "source.test": "Teste de fonte",
    "source.error_viewed": "Detalhes do erro da fonte abertos",
    "source.search_failed": "Falha na busca da fonte",
    "source.tool_failed": "Falha numa função da fonte",
    "source.responder_failed": "Falha na resposta da fonte",
    "source.credential_failed": "Falha ao ler credencial",
    "source.device_failed": "Falha na máquina da fonte",
    "folder.create": "Pasta criada",
    "folder.update": "Pasta alterada",
    "folder.delete": "Pasta excluída",
    "provider.create": "Provedor criado",
    "provider.update": "Provedor alterado",
    "provider.test": "Teste de provedor",
    "provider.models": "Modelos do provedor buscados",
    "provider.delete": "Provedor excluído",
    "provider.key_in_url": "Chave no endereço liberada",
    "provider.credential_failed": "Falha ao ler credencial do provedor",
    "provider.encrypt_failed": "Falha ao proteger chave",
    "provider.decrypt_failed": "Falha ao ler chave",
    "settings.update": "Configurações alteradas",
    "settings.ceilings": "Tetos alterados",
    "pdf_reader.upload": "Leitor de PDF enviado",
    "pdf_reader.delete": "Leitor de PDF excluído",
    "pdf_reader.test": "Leitor de PDF testado",
    "settings.new_screens": "Telas novas de Agentes alteradas",
    "audit.export": "Auditoria exportada",
    "knowledge.base_save": "Base de conhecimento salva",
    "knowledge.base_delete": "Base de conhecimento excluída",
    "knowledge.document_add": "Documento adicionado",
    "knowledge.document_download": "Documento baixado",
    "knowledge.document_reprocess": "Documento reprocessado",
    "knowledge.document_revoke": "Documento revogado",
    "knowledge.search_failed": "Falha na busca do Conhecimento",
    "mcp.create": "Servidor MCP cadastrado",
    "mcp.update": "Servidor MCP alterado",
    "mcp.delete": "Servidor MCP excluído",
    "mcp.test": "Servidor MCP testado",
    "mcp.connect": "Conta conectada ao servidor MCP",
    "mcp.disconnect": "Conta desconectada do servidor MCP",
    "mcp.credential_failed": "Falha ao ler credencial do servidor MCP",
    "mcp.token_failed": "Falha ao renovar login do servidor MCP",
    "mcp.tool_failed": "Falha em ferramenta MCP",
    "mcp.token.created": "Token do MCP do SAVANNAZ criado",
    "mcp.token.revoked": "Token do MCP do SAVANNAZ revogado",
    "mcp.settings.updated": "Configuração do MCP do SAVANNAZ alterada",
    "mcp.tool.updated": "Ferramenta do MCP do SAVANNAZ alterada",
};

// Duração de uma pergunta: "1,2 s", "850 ms", "2 min 05 s"; sem dado: "—".
export function formatDuration(ms: number | null | undefined): string {
    if (ms === null || ms === undefined || !Number.isFinite(ms) || ms < 0) return "—";
    if (ms < 1000) return `${Math.round(ms)} ms`;
    const seconds = ms / 1000;
    if (seconds < 60) return `${seconds.toLocaleString(intlLocale(), { maximumFractionDigits: 1 })} s`;
    const whole = Math.round(seconds);
    return `${Math.floor(whole / 60)} min ${String(whole % 60).padStart(2, "0")} s`;
}

// Taxa de sucesso de 0 a 1 em porcentagem; sem dado: "—".
export function formatRate(rate: number | null | undefined): string {
    if (rate === null || rate === undefined || !Number.isFinite(rate)) return "—";
    return `${(rate * 100).toLocaleString(intlLocale(), { maximumFractionDigits: 0 })}%`;
}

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

// Estados de uma execução (pergunta a um agente), iguais aos da API.
export const ASSISTANT_RUN_STATUS_LABELS: Record<AssistantRunStatus, string> = {
    na_fila: "Na fila",
    rodando: "Rodando",
    aguardando_aprovacao: "Aguardando aprovação",
    concluida: "Concluída",
    falhou: "Falhou",
    cancelada: "Cancelada",
    interrompida: "Interrompida",
};

// Execuções que ainda podem mudar sozinhas (a tela relê enquanto houver).
export const ASSISTANT_RUN_ACTIVE = new Set<AssistantRunStatus>(["na_fila", "rodando", "aguardando_aprovacao"]);

// Cor do selo de estado: verde, amarelo (em andamento), vermelho ou cinza.
export function runStatusTone(status: AssistantRunStatus | AssistantRunStepStatus): "active" | "warning" | "revoked" | "off" {
    if (status === "concluida" || status === "ok" || status === "aprovada") return "active";
    if (status === "falhou" || status === "negada" || status === "interrompida") return "revoked";
    if (status === "cancelada") return "off";
    return "warning";
}

export const ASSISTANT_RUN_STEP_KIND_LABELS: Record<AssistantRunStepKind, string> = {
    ia: "IA",
    fonte: "Fonte",
    conhecimento: "Conhecimento",
    aprovacao: "Aprovação",
    mcp: "Ferramenta MCP",
    leitor_pdf: "Leitura de arquivo",
};

export const ASSISTANT_RUN_STEP_STATUS_LABELS: Record<AssistantRunStepStatus, string> = {
    rodando: "Rodando",
    ok: "Concluída",
    falhou: "Falhou",
    cancelada: "Cancelada",
    aguardando: "Aguardando",
    aprovada: "Aprovada",
    negada: "Negada",
    interrompida: "Interrompida",
};

// Nome curto e único dos dois tipos de fonte, igual em todas as telas.
export const SOURCE_MODE_LABELS = {
    tools: "Ferramentas da IA do Lion",
    responder: "Responde sozinha",
} as const;
