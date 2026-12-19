// ============================================================
// SAVANNAZ BABOON - AGENTES - MAPA DAS PÁGINAS
// ============================================================
//
// Cada área dos Agentes é uma página própria no menu da esquerda
// (Inteligência artificial). Este arquivo é a única fonte de
// "quem vê o quê": o menu e a página usam as mesmas regras.
// A autoridade é o servidor (baboon/ai_access.py); agentAccess()
// espelha a regra dele: Assistants:manage inclui tudo, gerenciar
// inclui criar e criar inclui ver.
//
// Páginas com mais de um painel (Conhecimento e Ferramentas)
// mostram abas internas, escolhidas por ?aba=.
// O endereço antigo /agentes?aba=<painel> continua valendo:
// legacyPanelTarget() diz para onde ele leva agora.
// ============================================================

import { Activity, Bot, BookOpen, MessagesSquare, PlugZap, ScrollText, Settings2, Wrench, type LucideIcon } from "lucide-react";

export type AgentPanel =
    | "chat" | "assistants" | "knowledge" | "vectors" | "sources"
    | "readers" | "mcp" | "connections" | "providers" | "settings" | "runs" | "audit";

export type AgentSectionId =
    | "catalogo" | "conversas" | "conhecimento" | "ferramentas"
    | "provedores" | "execucoes" | "auditoria" | "configuracoes";

export interface AgentAccess {
    canUse: boolean;
    canCreate: boolean;
    canManage: boolean;
    canAudit: boolean;
    /** Fontes, Servidores MCP e Leitores de PDF. Editar um item depende de can_edit, que vem do servidor. */
    viewTools: boolean;
    createTools: boolean;
    /** Provedores de IA e Bancos de vetores. */
    viewConnections: boolean;
    manageConnections: boolean;
    newScreens: boolean;
}

/** Permissões que abrem pelo menos uma página dos Agentes. */
export const AGENT_PERMISSIONS = [
    "Assistants:use", "Assistants:create", "Assistants:manage", "Assistants:audit",
    "AITools:view", "AITools:create", "AITools:manage",
    "AIConnections:view", "AIConnections:manage",
];

export function agentAccess(can: (permission: string) => boolean, newScreens: boolean): AgentAccess {
    const canManage = can("Assistants:manage");
    const createTools = canManage || can("AITools:manage") || can("AITools:create");
    const manageConnections = canManage || can("AIConnections:manage");
    return {
        canUse: can("Assistants:use"),
        canCreate: can("Assistants:create"),
        canManage,
        canAudit: can("Assistants:audit"),
        createTools,
        viewTools: createTools || can("AITools:view"),
        manageConnections,
        viewConnections: manageConnections || can("AIConnections:view"),
        newScreens,
    };
}

export interface AgentSubPanel {
    panel: AgentPanel;
    /** Valor de ?aba=; o primeiro painel da página não usa ?aba=. */
    slug: string;
    label: string;
}

export interface AgentSection {
    id: AgentSectionId;
    /** Caminho da página. */
    path: string;
    /** Rótulo no menu da esquerda. */
    label: string;
    title: string;
    description: string;
    icon: LucideIcon;
    panels: AgentSubPanel[];
}

export const AGENT_SECTIONS: AgentSection[] = [
    {
        id: "catalogo", path: "/agentes", label: "Agentes", title: "Agentes",
        description: "Crie, teste e publique os agentes. Cada pessoa só vê os agentes liberados para o perfil dela.",
        icon: Bot, panels: [{ panel: "assistants", slug: "", label: "Agentes" }],
    },
    {
        id: "conversas", path: "/agentes/conversas", label: "Conversas", title: "Conversas",
        description: "Pergunte aos agentes publicados e retome conversas anteriores.",
        icon: MessagesSquare, panels: [{ panel: "chat", slug: "", label: "Conversas" }],
    },
    {
        id: "conhecimento", path: "/agentes/conhecimento", label: "Conhecimento", title: "Conhecimento",
        description: "Bases de documentos e sites que os agentes consultam, e onde ficam os vetores da busca por significado.",
        icon: BookOpen,
        panels: [
            { panel: "knowledge", slug: "", label: "Bases" },
            { panel: "vectors", slug: "vetores", label: "Bancos de vetores" },
        ],
    },
    {
        id: "ferramentas", path: "/agentes/ferramentas", label: "Ferramentas", title: "Ferramentas",
        description: "Servidores MCP e fontes Python que os agentes chamam, leitores de PDF próprios e a sua conta nos servidores que pedem login.",
        icon: Wrench,
        panels: [
            { panel: "mcp", slug: "", label: "Servidores MCP" },
            { panel: "sources", slug: "fontes", label: "Fontes Python" },
            { panel: "readers", slug: "leitores", label: "Leitores de PDF" },
            { panel: "connections", slug: "contas", label: "Minhas contas" },
        ],
    },
    {
        id: "provedores", path: "/agentes/provedores", label: "Provedores de IA", title: "Provedores de IA",
        description: "As IAs que os agentes usam, os modelos e onde fica a chave de cada uma.",
        icon: PlugZap, panels: [{ panel: "providers", slug: "", label: "Provedores de IA" }],
    },
    {
        id: "execucoes", path: "/agentes/execucoes", label: "Execuções", title: "Execuções",
        description: "Cada pergunta, as etapas que ela fez e a máquina que respondeu.",
        icon: Activity, panels: [{ panel: "runs", slug: "", label: "Execuções" }],
    },
    {
        id: "auditoria", path: "/agentes/auditoria", label: "Auditoria", title: "Auditoria",
        description: "Quem criou, mudou, publicou ou usou cada agente, e quando.",
        icon: ScrollText, panels: [{ panel: "audit", slug: "", label: "Auditoria" }],
    },
    {
        id: "configuracoes", path: "/agentes/configuracoes", label: "Configurações", title: "Configurações",
        description: "Limites e tetos das perguntas, valendo para todos os agentes.",
        icon: Settings2, panels: [{ panel: "settings", slug: "", label: "Configurações" }],
    },
];

export function panelAllowed(panel: AgentPanel, access: AgentAccess): boolean {
    const { canUse, canCreate, canManage, canAudit, viewTools, createTools, viewConnections, newScreens } = access;
    const anyAccess = canUse || canCreate || canManage || canAudit;
    switch (panel) {
        case "chat": return canUse;
        case "assistants": return canCreate || canManage;
        case "knowledge": return anyAccess && newScreens;
        case "vectors": return viewConnections && newScreens;
        case "sources": return viewTools;
        case "readers": return viewTools;
        case "mcp": return viewTools && newScreens;
        case "connections": return (anyAccess || createTools) && newScreens;
        case "providers": return viewConnections;
        case "settings": return canManage;
        case "runs": return anyAccess && newScreens;
        case "audit": return canAudit;
    }
}

export function allowedPanels(section: AgentSection, access: AgentAccess): AgentSubPanel[] {
    return section.panels.filter((sub) => panelAllowed(sub.panel, access));
}

export function visibleSections(access: AgentAccess): AgentSection[] {
    return AGENT_SECTIONS.filter((section) => allowedPanels(section, access).length > 0);
}

export function sectionById(id: string | undefined): AgentSection | undefined {
    return AGENT_SECTIONS.find((section) => section.id === id);
}

/** /agentes?aba=<painel antigo> -> novo endereço; undefined se não é painel antigo. */
export function legacyPanelTarget(aba: string | null): string | undefined {
    if (!aba) return undefined;
    for (const section of AGENT_SECTIONS) {
        const sub = section.panels.find((item) => item.panel === aba);
        if (sub) return sub.slug ? `${section.path}?aba=${sub.slug}` : section.path;
    }
    return undefined;
}
