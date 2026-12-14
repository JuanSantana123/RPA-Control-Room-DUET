// ============================================================
// SAVANNAZ BABOON - PÁGINA DO MCP
// ============================================================
//
// Baboon é a área de IA do Lion. Hoje tem o MCP; depois virão
// Chatbots e Modelos de IA, todos dentro desta área.
//
// Uma única rota (/baboon/mcp) com abas na própria página, para
// não colidir com os endereços da API em /baboon/mcp/...
//
// Abas por permissão:
// - Meus tokens  -> MCP:access (e, com MCP:manage, todos os tokens);
// - Ferramentas  -> MCP:manage;
// - Auditoria    -> MCP:audit.
// ============================================================

import { KeyRound, ScrollText, Wrench, type LucideIcon } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";

import McpAuditPanel from "../components/baboon/McpAuditPanel";
import McpTokensPanel from "../components/baboon/McpTokensPanel";
import McpToolsPanel from "../components/baboon/McpToolsPanel";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { runtimeConfig } from "../config/runtime";
import { useAuth } from "../context/useAuth";
import { useMcpResource } from "../hooks/baboon/useMcpResource";
import { baboonApi } from "../services/baboonApi";

type BaboonTab = "tokens" | "tools" | "audit";

// Endereço configurado nos clientes de IA. Vem do mesmo runtime
// usado pelo cliente da API, para não fixar host em componente.
const MCP_ENDPOINT_URL = `${runtimeConfig.apiBaseUrl}/mcp`;

const TABS: Array<{ id: BaboonTab; label: string; description: string; icon: LucideIcon }> = [
    { id: "tokens", label: "Meus tokens", description: "Conectar clientes de IA", icon: KeyRound },
    { id: "tools", label: "Ferramentas", description: "O que a IA pode fazer", icon: Wrench },
    { id: "audit", label: "Auditoria", description: "Quem fez o quê", icon: ScrollText },
];

export default function Baboon() {
    const { can } = useAuth();
    const [searchParams, setSearchParams] = useSearchParams();
    const canAccess = can("MCP:access");
    const canManage = can("MCP:manage");
    const canAudit = can("MCP:audit");

    const allowed: Record<BaboonTab, boolean> = { tokens: canAccess, tools: canManage, audit: canAudit };
    const visibleTabs = TABS.filter((tab) => allowed[tab.id]);
    const requested = searchParams.get("aba") as BaboonTab | null;
    const active: BaboonTab | undefined = requested && allowed[requested] ? requested : visibleTabs[0]?.id;
    const [focusTarget, setFocusTarget] = useState<BaboonTab | null>(null);

    const toolNames = useMcpResource(baboonApi.listTools, {
        enabled: canManage && active === "audit",
        errorMessage: "Não foi possível carregar a lista de ferramentas.",
    });

    const select = (tab: BaboonTab) => {
        setSearchParams(tab === visibleTabs[0]?.id ? {} : { aba: tab }, { replace: true });
    };

    // Setas movem entre as abas, como no padrão de tablist.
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
                eyebrow="SAVANNAZ BABOON · INTELIGÊNCIA ARTIFICIAL"
                title="MCP"
                description="Conecte clientes de IA, como Claude e Codex, ao Lion com segurança: cada pessoa usa o próprio token e só o que o perfil dela permite."
            />

            <FeedbackBanner
                tone="info"
                title="Endereço para os clientes de IA"
                message={`Endereço do MCP: ${MCP_ENDPOINT_URL}. Envie o token no cabeçalho Authorization: Bearer. Nesta versão só as ferramentas de leitura respondem; as de execução chegam na próxima entrega.`}
            />

            {!active ? (
                <FeedbackBanner
                    tone="error"
                    title="Acesso ao MCP restrito"
                    message="Seu perfil não tem acesso ao MCP."
                    hint="Peça a permissão MCP:access ao administrador do Lion."
                />
            ) : (
                <>
                    <div className="baboon-tabs" role="tablist" aria-label="Áreas do MCP">
                        {visibleTabs.map(({ id, label, description, icon: Icon }, index) => (
                            <button
                                key={id}
                                type="button"
                                role="tab"
                                id={`baboon-tab-${id}`}
                                aria-selected={active === id}
                                aria-controls={`baboon-panel-${id}`}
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
                        id={`baboon-panel-${active}`}
                        aria-labelledby={`baboon-tab-${active}`}
                    >
                        {active === "tokens" && <McpTokensPanel canManage={canManage} />}
                        {active === "tools" && <McpToolsPanel />}
                        {active === "audit" && <McpAuditPanel toolNames={(toolNames.data ?? []).map((tool) => tool.name)} />}
                    </div>
                </>
            )}
        </div>
    );
}
