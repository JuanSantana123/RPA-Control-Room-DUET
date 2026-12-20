import type { AssistantPublicItem, AssistantToolKind } from "../../../types/baboonAssistants";

export interface ChatSuggestion {
    kind: AssistantToolKind | "general";
    title: string;
    hint: string | null;
    // Texto que vai para a caixa. A pessoa completa e envia.
    text: string;
}

const BY_KIND: Record<AssistantToolKind, ChatSuggestion> = {
    knowledge: { kind: "knowledge", title: "Consultar documentos", hint: "Procura na base de conhecimento do agente.", text: "Procure nos documentos: " },
    source: { kind: "source", title: "Pesquisar informações", hint: "Busca nas fontes ligadas ao agente.", text: "Pesquise informações sobre " },
    mcp: { kind: "mcp", title: "Executar ferramenta", hint: "Usa uma ferramenta liberada para o agente.", text: "Use a ferramenta para " },
};
const GENERAL: ChatSuggestion = { kind: "general", title: "Conhecer o agente", hint: "Pergunta no que ele pode ajudar.", text: "No que você pode me ajudar?" };

/** Uma sugestão por tipo de ferramenta que o agente publicado tem. */
export function toolSuggestions(agent: AssistantPublicItem | null): ChatSuggestion[] {
    return (agent?.tool_kinds ?? []).map((kind) => BY_KIND[kind]).filter(Boolean);
}

/** Primeiro as perguntas prontas do agente; sem elas, o que ele consegue fazer. */
export function chatSuggestions(agent: AssistantPublicItem | null, usePrompts: boolean): ChatSuggestion[] {
    if (!agent) return [];
    const prompts = usePrompts ? agent.starter_prompts ?? [] : [];
    if (prompts.length) return prompts.map((text) => ({ kind: "general", title: text, hint: null, text }));
    return [...toolSuggestions(agent), GENERAL];
}
