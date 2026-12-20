import type { AssistantPublicItem, AssistantToolKind } from "../../../types/baboonAssistants";
import { t } from "../../../i18n/index.ts";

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
    knowledge: { kind: "knowledge", get title() { return t("Consultar documentos"); }, get hint() { return t("Procura na base de conhecimento do agente."); }, get text() { return `${t("Procure nos documentos:")} `; } },
    source: { kind: "source", get title() { return t("Pesquisar informações"); }, get hint() { return t("Busca nas fontes ligadas ao agente."); }, get text() { return `${t("Pesquise informações sobre")} `; } },
    mcp: { kind: "mcp", get title() { return t("Executar ferramenta"); }, get hint() { return t("Usa uma ferramenta liberada para o agente."); }, get text() { return `${t("Use a ferramenta para")} `; } },
};
const GENERAL: ChatSuggestion = { kind: "general", get title() { return t("Conhecer o agente"); }, get hint() { return t("Pergunta no que ele pode ajudar."); }, get text() { return t("No que você pode me ajudar?"); } };

/** Uma sugestão por tipo de ferramenta que o agente publicado tem. */
export function toolSuggestions(agent: AssistantPublicItem | null): ChatSuggestion[] {
    return (agent?.tool_kinds ?? []).map((kind) => BY_KIND[kind]).filter(Boolean);
}

const GROUP_TITLE: Record<AssistantToolKind, string> = { get knowledge() { return t("Documentos"); }, get source() { return t("Fontes"); }, mcp: "MCP" };
const TOOL_TEXT: Record<AssistantToolKind, (name: string) => string> = {
    knowledge: (name) => `${t("Procure em \"{name}\":", { name })} `,
    source: (name) => `${t("Pesquise em \"{name}\" sobre", { name })} `,
    mcp: (name) => `${t("Use a ferramenta \"{name}\" para", { name })} `,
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
