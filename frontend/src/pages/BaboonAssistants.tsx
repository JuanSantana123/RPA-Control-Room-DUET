// ============================================================
// SAVANNAZ BABOON - PÁGINAS DOS AGENTES
// ============================================================
//
// Cada área dos Agentes é uma página própria, aberta pelo menu
// da esquerda (Inteligência artificial):
//
// - /agentes               -> Agentes (catálogo e editor);
// - /agentes/conversas     -> Conversas;
// - /agentes/conhecimento  -> Bases e Bancos de vetores;
// - /agentes/ferramentas   -> Servidores MCP, Fontes Python,
//                             Leitores de PDF e Minhas contas;
// - /agentes/provedores    -> Provedores de IA;
// - /agentes/execucoes     -> Execuções;
// - /agentes/auditoria     -> Auditoria;
// - /agentes/uso           -> Uso e custos (Uso e Preços);
// - /agentes/configuracoes -> Configurações.
//
// Quem vê o quê fica em agentSections.ts (o mesmo do menu).
// O endereço antigo /agentes?aba=<painel> leva para a página nova.
// ============================================================

import { useState, type KeyboardEvent } from "react";
import { Navigate, useLocation, useSearchParams } from "react-router-dom";

import AssistantAuditPanel from "../components/baboon/assistants/AssistantAuditPanel";
import AssistantChatPanel from "../components/baboon/assistants/AssistantChatPanel";
import AssistantKnowledgePanel from "../components/baboon/assistants/AssistantKnowledgePanel";
import AssistantMcpConnectionsPanel from "../components/baboon/assistants/AssistantMcpConnectionsPanel";
import AssistantMcpServersPanel from "../components/baboon/assistants/AssistantMcpServersPanel";
import AssistantRunsPanel from "../components/baboon/assistants/AssistantRunsPanel";
import AssistantProvidersPanel from "../components/baboon/assistants/AssistantProvidersPanel";
import AssistantVectorStoresPanel from "../components/baboon/assistants/AssistantVectorStoresPanel";
import AssistantSettingsPanel from "../components/baboon/assistants/AssistantSettingsPanel";
import AssistantUsagePanel from "../components/baboon/assistants/AssistantUsagePanel";
import AssistantBudgetsPanel from "../components/baboon/assistants/AssistantBudgetsPanel";
import AssistantPricesPanel from "../components/baboon/assistants/AssistantPricesPanel";
import AssistantSourcesPanel from "../components/baboon/assistants/AssistantSourcesPanel";
import AssistantsAdminPanel from "../components/baboon/assistants/AssistantsAdminPanel";
import PdfReaderPackages from "../components/baboon/assistants/PdfReaderPackages";
import {
    AGENT_PERMISSIONS,
    agentAccess,
    allowedPanels,
    legacyPanelTarget,
    sectionById,
    visibleSections,
    type AgentPanel,
    type AgentSectionId,
} from "../components/baboon/assistants/agentSections";
import { AgentHeaderSlotProvider } from "../components/baboon/assistants/agentUi";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { useAuth } from "../context/useAuth";
import { useAgentScreens } from "../hooks/baboon/useAgentScreens";
import { t } from "../i18n/index.ts";

export default function BaboonAssistants({ section: sectionId = "catalogo" }: { section?: AgentSectionId }) {
    const { can } = useAuth();
    const location = useLocation();
    const [searchParams, setSearchParams] = useSearchParams();
    const canAct = can("Assistants:act");
    // Chave "Telas novas de Agentes"; sem ela confirmada, as telas de antes.
    const screens = useAgentScreens(AGENT_PERMISSIONS.some(can));
    const access = agentAccess(can, screens.newScreens);
    const { canUse, canCreate, canManage, canAudit } = access;
    const [focusTarget, setFocusTarget] = useState<AgentPanel | null>(null);
    // Lugar no cabeçalho onde cada painel põe os botões principais.
    const [headerSlot, setHeaderSlot] = useState<HTMLDivElement | null>(null);

    const section = sectionById(sectionId) ?? sectionById("catalogo")!;
    const panels = allowedPanels(section, access);
    const aba = searchParams.get("aba");

    // Endereço antigo (/agentes?aba=<painel>): leva à página nova.
    if (sectionId === "catalogo" && aba) {
        const target = legacyPanelTarget(aba);
        if (target && target !== `${location.pathname}${location.search}`) {
            return <Navigate replace to={`${target}${location.hash}`} />;
        }
    }

    // A chave das telas novas ainda está carregando: não decide nada.
    if (!panels.length && screens.loading) {
        return <div className="page-container baboon-page" aria-busy="true" />;
    }

    // Sem acesso a esta página: vai para a primeira que a pessoa pode ver.
    if (!panels.length) {
        const first = visibleSections(access)[0];
        if (first && first.id !== section.id) return <Navigate replace to={first.path} />;
    }

    const active = panels.find((sub) => sub.slug && sub.slug === aba) ?? panels[0];

    const select = (index: number) => {
        const sub = panels[index];
        if (!sub) return;
        setSearchParams(sub === panels[0] ? {} : { aba: sub.slug }, { replace: true });
    };

    const onTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const last = panels.length - 1;
        const next = event.key === "Home" ? 0
            : event.key === "End" ? last
                : event.key === "ArrowRight" ? (index === last ? 0 : index + 1)
                    : (index === 0 ? last : index - 1);
        select(next);
        setFocusTarget(panels[next]?.panel ?? null);
    };

    const renderPanel = (panel: AgentPanel) => {
        switch (panel) {
            case "chat": return <AssistantChatPanel newScreens={screens.newScreens} />;
            case "assistants": return <AssistantsAdminPanel canManage={canManage} canAct={canAct} newScreens={screens.newScreens} />;
            case "knowledge": return <AssistantKnowledgePanel canCreate={canCreate || canManage} />;
            case "vectors": return <AssistantVectorStoresPanel canManage={access.manageConnections} />;
            case "sources": return <AssistantSourcesPanel canCreate={access.createTools} />;
            case "readers": return <PdfReaderPackages canCreate={access.createTools} />;
            case "mcp": return <AssistantMcpServersPanel canCreate={access.createTools} />;
            case "connections": return <AssistantMcpConnectionsPanel />;
            case "providers": return <AssistantProvidersPanel canManage={access.manageConnections} showModelOptions={screens.newScreens} />;
            case "settings": return <AssistantSettingsPanel newScreens={screens.newScreens} onNewScreensChange={screens.save} />;
            case "runs": return <AssistantRunsPanel canAudit={canAudit} canEdit={canCreate || canManage} canManage={canManage} canUse={canUse} />;
            case "audit": return <AssistantAuditPanel showDuration={screens.newScreens} />;
            case "usage": return <AssistantUsagePanel />;
            case "prices": return <AssistantPricesPanel canManage={access.manageConnections} />;
            case "budgets": return <AssistantBudgetsPanel canManage={access.manageConnections} />;
        }
    };

    return (
        <div className="page-container baboon-page">
            <PageHeader
                eyebrow={t("SAVANNAZ · INTELIGÊNCIA ARTIFICIAL")}
                title={section.title}
                description={section.description}
                actions={<div ref={setHeaderSlot} className="agent-header-actions" />}
            />
            <AgentHeaderSlotProvider value={headerSlot}>
            {active && section.id === "uso" && (
                <FeedbackBanner
                    title={t("Valores de referência")}
                    message={t("O valor oficial e o limite de gasto ficam no provedor da IA. Configure o limite lá.")}
                />
            )}

            {!active ? (
                <FeedbackBanner
                    tone="error"
                    title={t("Acesso aos Agentes restrito")}
                    message={t("Seu perfil não tem acesso aos Agentes.")}
                    hint={t("Peça ao administrador do Lion a permissão Assistants:use, para conversar, ou AITools:view, para ver as ferramentas.")}
                />
            ) : panels.length === 1 ? (
                <div className="baboon-panel" id={`assistant-panel-${active.panel}`}>
                    {renderPanel(active.panel)}
                </div>
            ) : (
                <>
                    <div className="baboon-tabs baboon-tabs--compact agent-subtabs" role="tablist" aria-label={t("Áreas de {title}", { title: section.title })}>
                        {panels.map((sub, index) => (
                            <button
                                key={sub.panel}
                                type="button"
                                role="tab"
                                id={`assistant-tab-${sub.panel}`}
                                aria-selected={active === sub}
                                aria-controls={`assistant-panel-${sub.panel}`}
                                tabIndex={active === sub ? 0 : -1}
                                className={`baboon-tab${active === sub ? " is-active" : ""}`}
                                ref={(element) => {
                                    if (element && focusTarget === sub.panel) {
                                        element.focus();
                                        setFocusTarget(null);
                                    }
                                }}
                                onClick={() => select(index)}
                                onKeyDown={(event) => onTabKeyDown(event, index)}
                            >
                                <span><strong>{sub.label}</strong></span>
                            </button>
                        ))}
                    </div>

                    <div
                        className="baboon-panel"
                        role="tabpanel"
                        id={`assistant-panel-${active.panel}`}
                        aria-labelledby={`assistant-tab-${active.panel}`}
                    >
                        {renderPanel(active.panel)}
                    </div>
                </>
            )}
            </AgentHeaderSlotProvider>
        </div>
    );
}
