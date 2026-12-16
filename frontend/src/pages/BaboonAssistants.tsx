// ============================================================
// SAVANNAZ BABOON - PÁGINA DOS ASSISTENTES
// ============================================================
//
// Assistentes são chatbots que respondem com base em fontes de
// conhecimento publicadas pela TI (código Python em ZIP).
// Separados dos robôs: não usam Dispositivos nem execuções.
//
// Abas por permissão:
// - Conversar   -> Assistants:use;
// - Assistentes -> Assistants:create ou Assistants:manage;
// - Fontes de conhecimento -> Assistants:manage;
// - Provedores  -> Assistants:manage;
// - Configurações -> Assistants:manage;
// - Auditoria   -> Assistants:audit.
// ============================================================

import { Bot, Database, MessagesSquare, PlugZap, ScrollText, Settings2, type LucideIcon } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";

import AssistantAuditPanel from "../components/baboon/assistants/AssistantAuditPanel";
import AssistantChatPanel from "../components/baboon/assistants/AssistantChatPanel";
import AssistantProvidersPanel from "../components/baboon/assistants/AssistantProvidersPanel";
import AssistantSettingsPanel from "../components/baboon/assistants/AssistantSettingsPanel";
import AssistantSourcesPanel from "../components/baboon/assistants/AssistantSourcesPanel";
import AssistantsAdminPanel from "../components/baboon/assistants/AssistantsAdminPanel";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { useAuth } from "../context/useAuth";

type AssistantTab = "chat" | "assistants" | "sources" | "providers" | "settings" | "audit";

const TABS: Array<{ id: AssistantTab; label: string; description: string; icon: LucideIcon }> = [
    { id: "chat", label: "Conversar", description: "Perguntar aos assistentes", icon: MessagesSquare },
    { id: "assistants", label: "Assistentes", description: "Criar e publicar", icon: Bot },
    { id: "sources", label: "Fontes de conhecimento", description: "ZIP da TI: busca ou responde", icon: Database },
    { id: "providers", label: "Provedores de IA", description: "A IA do Lion e a chave dela", icon: PlugZap },
    { id: "settings", label: "Configurações", description: "Limites e tetos das perguntas", icon: Settings2 },
    { id: "audit", label: "Auditoria", description: "Quem fez o quê", icon: ScrollText },
];

export default function BaboonAssistants() {
    const { can } = useAuth();
    const [searchParams, setSearchParams] = useSearchParams();
    const canUse = can("Assistants:use");
    const canCreate = can("Assistants:create");
    const canManage = can("Assistants:manage");
    const canAct = can("Assistants:act");
    const canAudit = can("Assistants:audit");

    const allowed: Record<AssistantTab, boolean> = {
        chat: canUse,
        assistants: canCreate || canManage,
        sources: canManage,
        providers: canManage,
        settings: canManage,
        audit: canAudit,
    };
    const visibleTabs = TABS.filter((tab) => allowed[tab.id]);
    const requested = searchParams.get("aba") as AssistantTab | null;
    const active: AssistantTab | undefined = requested && allowed[requested] ? requested : visibleTabs[0]?.id;
    const [focusTarget, setFocusTarget] = useState<AssistantTab | null>(null);

    const select = (tab: AssistantTab) => {
        setSearchParams(tab === visibleTabs[0]?.id ? {} : { aba: tab }, { replace: true });
    };

    const onTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const last = visibleTabs.length - 1;
        const next = event.key === "Home" ? 0
            : event.key === "End" ? last
                : event.key === "ArrowRight" ? (index === last ? 0 : index + 1)
                    : (index === 0 ? last : index - 1);
        const tab = visibleTabs[next]?.id;
        if (!tab) return;
        select(tab);
        setFocusTarget(tab);
    };

    return (
        <div className="page-container baboon-page">
            <PageHeader
                eyebrow="SAVANNAZ · INTELIGÊNCIA ARTIFICIAL"
                title="Assistentes"
                description="Chatbots que respondem com base nos arquivos da empresa e citam de onde tiraram a resposta. Cada pessoa só vê os assistentes liberados para o perfil dela."
            />

            {!active ? (
                <FeedbackBanner
                    tone="error"
                    title="Acesso aos Assistentes restrito"
                    message="Seu perfil não tem acesso aos Assistentes."
                    hint="Peça a permissão Assistants:use ao administrador do Lion."
                />
            ) : (
                <>
                    <div className="baboon-tabs" role="tablist" aria-label="Áreas dos Assistentes">
                        {visibleTabs.map(({ id, label, description, icon: Icon }, index) => (
                            <button
                                key={id}
                                type="button"
                                role="tab"
                                id={`assistant-tab-${id}`}
                                aria-selected={active === id}
                                aria-controls={`assistant-panel-${id}`}
                                tabIndex={active === id ? 0 : -1}
                                className={`baboon-tab${active === id ? " is-active" : ""}`}
                                ref={(element) => {
                                    if (element && focusTarget === id) {
                                        element.focus();
                                        setFocusTarget(null);
                                    }
                                }}
                                onClick={() => select(id)}
                                onKeyDown={(event) => onTabKeyDown(event, index)}
                            >
                                <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
                                <span><strong>{label}</strong><small>{description}</small></span>
                            </button>
                        ))}
                    </div>

                    <div
                        className="baboon-panel"
                        role="tabpanel"
                        id={`assistant-panel-${active}`}
                        aria-labelledby={`assistant-tab-${active}`}
                    >
                        {active === "chat" && <AssistantChatPanel />}
                        {active === "assistants" && <AssistantsAdminPanel canManage={canManage} canAct={canAct} />}
                        {active === "sources" && <AssistantSourcesPanel />}
                        {active === "providers" && <AssistantProvidersPanel />}
                        {active === "settings" && <AssistantSettingsPanel />}
                        {active === "audit" && <AssistantAuditPanel />}
                    </div>
                </>
            )}
        </div>
    );
}
