import type { AssistantPublicItem, AssistantToolKind } from "../../../types/baboonAssistants";

export interface ChatSuggestion {
    kind: AssistantToolKind | "general";
    title: string;
    hint: string | null;
    // Texto que vai para a caixa. A pessoa completa e envia.
    text: string;
}

export interface ToolChoice extends ChatSuggestion {
    group: string;
    icon: string | null;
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

const GROUP_TITLE: Record<AssistantToolKind, string> = { knowledge: "Documentos", source: "Fontes", mcp: "MCP" };
const TOOL_TEXT: Record<AssistantToolKind, (name: string) => string> = {
    knowledge: (name) => `Procure em "${name}": `,
    source: (name) => `Pesquise em "${name}" sobre `,
    mcp: (name) => `Use a ferramenta "${name}" para `,
};

/** Ferramentas do agente pelo nome, em grupos. Lion antigo manda só os tipos. */
export function toolChoices(agent: AssistantPublicItem | null): ToolChoice[] {
    if (!agent?.tool_groups) return toolSuggestions(agent).map((item) => ({ ...item, group: "", icon: null }));
    return agent.tool_groups.flatMap((group) => group.items.map((name) => ({
        kind: group.kind, title: name, hint: null, text: TOOL_TEXT[group.kind](name),
        group: group.name ?? GROUP_TITLE[group.kind], icon: group.icon,
    })));
}

/** Primeiro as perguntas prontas do agente; sem elas, o que ele consegue fazer. */
export function chatSuggestions(agent: AssistantPublicItem | null, usePrompts: boolean): ChatSuggestion[] {
    if (!agent) return [];
    const prompts = usePrompts ? agent.starter_prompts ?? [] : [];
    if (prompts.length) return prompts.map((text) => ({ kind: "general", title: text, hint: null, text }));
    return [...toolSuggestions(agent), GENERAL];
}
