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
import { t } from "../../../i18n/index.ts";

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
    get "chat.ask"() { return t("Pergunta"); },
    get "chat.action"() { return t("Ação do agente"); },
    get "chat.download"() { return t("Download de arquivo"); },
    get "chat.action_expire_failed"() { return t("Falha ao vencer ação pendente"); },
    get "chat.session_close_failed"() { return t("Falha ao encerrar sessão do provedor"); },
    get "chat.cancel"() { return t("Pergunta cancelada"); },
    get "chat.fallback"() { return t("Reserva usada"); },
    get "chat.fallback_skipped"() { return t("Provedor reserva pulado"); },
    get "chat.memory_summary_failed"() { return t("Falha ao resumir a conversa"); },
    get "chat.attachment.upload"() { return t("Anexo enviado"); },
    get "chat.attachment.download"() { return t("Anexo baixado"); },
    get "chat.attachment.incorporate"() { return t("Anexo incorporado à base"); },
    get "conversation.rename"() { return t("Conversa renomeada"); },
    get "conversation.delete"() { return t("Conversa apagada"); },
    get "assistant.create"() { return t("Agente criado"); },
    get "assistant.update"() { return t("Agente alterado"); },
    get "assistant.can_act"() { return t("\"Pode agir\" alterado"); },
    get "assistant.strict_model"() { return t("\"Fixo estrito\" alterado"); },
    get "assistant.optimization"() { return t("Otimização de tokens alterada"); },
    get "ai_price.create"() { return t("Preço de modelo criado"); },
    get "ai_budget.create"() { return t("Orçamento de IA criado"); },
    get "ai_budget.update"() { return t("Orçamento de IA alterado"); },
    get "ai_budget.delete"() { return t("Orçamento de IA excluído"); },
    get "ai_budget.block"() { return t("Pergunta parada pelo orçamento de IA"); },
    get "assistant.publish"() { return t("Publicação de agente"); },
    get "assistant.unpublish"() { return t("Agente despublicado"); },
    get "assistant.publish_pending"() { return t("Publicação esperando máquinas"); },
    get "assistant.publish_ready"() { return t("Versão entrou no ar"); },
    get "assistant.publish_cancel"() { return t("Publicação em espera cancelada"); },
    get "assistant.device_add"() { return t("Máquina de IA adicionada"); },
    get "assistant.device_remove"() { return t("Máquina de IA tirada"); },
    get "assistant.device_retry"() { return t("Novo preparo de máquina pedido"); },
    get "assistant.device_failed"() { return t("Máquina de IA não ficou pronta"); },
    get "assistant.restore"() { return t("Agente voltou de versão"); },
    get "assistant.delete"() { return t("Agente excluído"); },
    get "assistant.duplicate"() { return t("Agente duplicado"); },
    get "assistant.guardrails"() { return t("Proteções alteradas"); },
    get "assistant.content_filter"() { return t("Filtro do agente alterado"); },
    get "chat.filter"() { return t("Filtro de conteúdo"); },
    get "source.create"() { return t("Fonte criada"); },
    get "source.update"() { return t("Fonte alterada"); },
    get "source.publish"() { return t("Nova versão de fonte"); },
    get "source.delete"() { return t("Fonte excluída"); },
    get "source.test"() { return t("Teste de fonte"); },
    get "source.error_viewed"() { return t("Detalhes do erro da fonte abertos"); },
    get "source.search_failed"() { return t("Falha na busca da fonte"); },
    get "source.tool_failed"() { return t("Falha numa função da fonte"); },
    get "source.responder_failed"() { return t("Falha na resposta da fonte"); },
    get "source.credential_failed"() { return t("Falha ao ler credencial"); },
    get "source.device_failed"() { return t("Falha na máquina da fonte"); },
    get "folder.create"() { return t("Pasta criada"); },
    get "folder.update"() { return t("Pasta alterada"); },
    get "folder.delete"() { return t("Pasta excluída"); },
    get "provider.create"() { return t("Provedor criado"); },
    get "provider.update"() { return t("Provedor alterado"); },
    get "provider.test"() { return t("Teste de provedor"); },
    get "provider.models"() { return t("Modelos do provedor buscados"); },
    get "provider.delete"() { return t("Provedor excluído"); },
    get "provider.key_in_url"() { return t("Chave no endereço liberada"); },
    get "provider.credential_failed"() { return t("Falha ao ler credencial do provedor"); },
    get "provider.encrypt_failed"() { return t("Falha ao proteger chave"); },
    get "provider.decrypt_failed"() { return t("Falha ao ler chave"); },
    get "settings.update"() { return t("Configurações alteradas"); },
    get "settings.ceilings"() { return t("Tetos alterados"); },
    get "pdf_reader.upload"() { return t("Leitor de PDF enviado"); },
    get "pdf_reader.delete"() { return t("Leitor de PDF excluído"); },
    get "pdf_reader.test"() { return t("Leitor de PDF testado"); },
    get "settings.new_screens"() { return t("Telas novas de Agentes alteradas"); },
    get "audit.export"() { return t("Auditoria exportada"); },
    get "knowledge.base_save"() { return t("Base de conhecimento salva"); },
    get "knowledge.base_delete"() { return t("Base de conhecimento excluída"); },
    get "knowledge.document_add"() { return t("Documento adicionado"); },
    get "knowledge.document_download"() { return t("Documento baixado"); },
    get "knowledge.document_reprocess"() { return t("Documento reprocessado"); },
    get "knowledge.document_revoke"() { return t("Documento revogado"); },
    get "knowledge.search_failed"() { return t("Falha na busca do Conhecimento"); },
    get "mcp.create"() { return t("Servidor MCP cadastrado"); },
    get "mcp.update"() { return t("Servidor MCP alterado"); },
    get "mcp.delete"() { return t("Servidor MCP excluído"); },
    get "mcp.test"() { return t("Servidor MCP testado"); },
    get "mcp.connect"() { return t("Conta conectada ao servidor MCP"); },
    get "mcp.disconnect"() { return t("Conta desconectada do servidor MCP"); },
    get "mcp.credential_failed"() { return t("Falha ao ler credencial do servidor MCP"); },
    get "mcp.token_failed"() { return t("Falha ao renovar login do servidor MCP"); },
    get "mcp.tool_failed"() { return t("Falha em ferramenta MCP"); },
    get "mcp.token.created"() { return t("Token do MCP do SAVANNAZ criado"); },
    get "mcp.token.revoked"() { return t("Token do MCP do SAVANNAZ revogado"); },
    get "mcp.settings.updated"() { return t("Configuração do MCP do SAVANNAZ alterada"); },
    get "mcp.tool.updated"() { return t("Ferramenta do MCP do SAVANNAZ alterada"); },
};

// Duração de uma pergunta: "1,2 s", "850 ms", "2 min 05 s"; sem dado: "—".
export function formatDuration(ms: number | null | undefined): string {
    if (ms === null || ms === undefined || !Number.isFinite(ms) || ms < 0) return "—";
    if (ms < 1000) return `${Math.round(ms)} ms`;
    const seconds = ms / 1000;
    if (seconds < 60) return `${seconds.toLocaleString(intlLocale(), { maximumFractionDigits: 1 })} s`;
    const whole = Math.round(seconds);
    return t("{whole} min {String} s", { whole: Math.floor(whole / 60), String: String(whole % 60).padStart(2, "0") });
}

// Taxa de sucesso de 0 a 1 em porcentagem; sem dado: "—".
export function formatRate(rate: number | null | undefined): string {
    if (rate === null || rate === undefined || !Number.isFinite(rate)) return "—";
    return `${(rate * 100).toLocaleString(intlLocale(), { maximumFractionDigits: 0 })}%`;
}

// Mesmos valores de AuditOutcome na API.
export const ASSISTANT_AUDIT_OUTCOME_LABELS: Record<string, string> = {
    get allowed() { return t("Permitido"); },
    get changed() { return t("Alterado"); },
    get approved() { return t("Aprovado"); },
    get denied() { return t("Negado"); },
    get denied_auto() { return t("Negado (sem \"Pode agir\")"); },
    get canceled() { return t("Cancelado"); },
    get expired() { return t("Venceu sem resposta"); },
    get error() { return t("Erro"); },
};

// Resultados mostrados em vermelho.
export const ASSISTANT_AUDIT_BAD_OUTCOMES = new Set(["error", "denied", "denied_auto", "canceled", "expired"]);

// Estados de uma execução (pergunta a um agente), iguais aos da API.
export const ASSISTANT_RUN_STATUS_LABELS: Record<AssistantRunStatus, string> = {
    get na_fila() { return t("Na fila"); },
    get rodando() { return t("Rodando"); },
    get aguardando_aprovacao() { return t("Aguardando aprovação"); },
    get concluida() { return t("Concluída"); },
    get falhou() { return t("Falhou"); },
    get cancelada() { return t("Cancelada"); },
    get interrompida() { return t("Interrompida"); },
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
    get ia() { return t("IA"); },
    get fonte() { return t("Fonte"); },
    get conhecimento() { return t("Conhecimento"); },
    get aprovacao() { return t("Aprovação"); },
    get mcp() { return t("Ferramenta MCP"); },
    get leitor_pdf() { return t("Leitura de arquivo"); },
};

export const ASSISTANT_RUN_STEP_STATUS_LABELS: Record<AssistantRunStepStatus, string> = {
    get rodando() { return t("Rodando"); },
    get ok() { return t("Concluída"); },
    get falhou() { return t("Falhou"); },
    get cancelada() { return t("Cancelada"); },
    get aguardando() { return t("Aguardando"); },
    get aprovada() { return t("Aprovada"); },
    get negada() { return t("Negada"); },
    get interrompida() { return t("Interrompida"); },
};

// Nome curto e único dos dois tipos de fonte, igual em todas as telas.
export const SOURCE_MODE_LABELS = {
    get tools() { return t("Ferramentas da IA do Lion"); },
    get responder() { return t("Responde sozinha"); },
} as const;
