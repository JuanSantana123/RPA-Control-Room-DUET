import { useState } from "react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../../context/useAuth";
import { LayoutDashboard, Monitor, Workflow, PlayCircle, History, CalendarClock, KeyRound, ShieldCheck, Users, FileText, LayoutTemplate, LogOut, Sparkles, ChevronDown, Variable, X, type LucideIcon } from "lucide-react";
import { BrandMark } from "../brand/BrandMark";
import { Button, IconButton } from "../ui/Button";
import { visibleSections } from "../baboon/assistants/agentSections";
import { useAgentScreens } from "../../hooks/baboon/useAgentScreens";

interface NavigationItem {
  to: string;
  label: string;
  permissions: string[];
  icon: LucideIcon;
  end?: boolean;
}

interface NavigationGroup {
  label: string;
  items: NavigationItem[];
  /** Grupo que abre e fecha; a escolha fica guardada neste navegador. */
  collapsible?: boolean;
  /** Acrescenta as páginas dos Agentes que a pessoa pode ver. */
  agentPages?: boolean;
}

const AI_GROUP_COLLAPSED_KEY = "savannaz.nav.ia.fechado";
const ASSISTANT_PERMISSIONS = ["Assistants:use", "Assistants:create", "Assistants:manage", "Assistants:audit"];

function readCollapsed(): boolean {
  try { return window.localStorage.getItem(AI_GROUP_COLLAPSED_KEY) === "1"; } catch { return false; }
}

const navigationGroups: NavigationGroup[] = [
  { label: "Automação", items: [
    { to: "/", label: "Visão geral", permissions: ["Dashboard:view"], icon: LayoutDashboard, end: true },
    { to: "/automations", label: "Automações", permissions: ["Development:view", "Robots:view", "Libraries:view"], icon: Workflow },
    { to: "/templates", label: "Templates", permissions: ["Templates:view"], icon: LayoutTemplate },
    { to: "/schedules", label: "Agendamentos", permissions: ["Schedules:view"], icon: CalendarClock },
  ]},
  { label: "Operações", items: [
    { to: "/devices", label: "Dispositivos", permissions: ["Agents:view"], icon: Monitor },
    { to: "/executions", label: "Execuções", permissions: ["Executions:view"], icon: PlayCircle },
    { to: "/history", label: "Histórico", permissions: ["History:view"], icon: History },
    { to: "/logs", label: "Logs do sistema", permissions: ["Logs:view"], icon: FileText },
  ]},
  // Inteligência artificial: o MCP do Lion e as páginas dos Agentes
  // (Agentes, Conversas, Conhecimento, Ferramentas, Provedores de IA,
  // Execuções, Auditoria e Configurações), cada uma no seu item.
  { label: "Inteligência artificial", collapsible: true, agentPages: true, items: [
    { to: "/baboon/mcp", label: "MCP", permissions: ["MCP:access", "MCP:manage", "MCP:audit"], icon: Sparkles },
  ]},
  { label: "Administração", items: [
    { to: "/variables", label: "Variáveis", permissions: ["Variables:view"], icon: Variable },
    { to: "/vault", label: "Credenciais", permissions: ["Vault:view"], icon: KeyRound },
    { to: "/roles", label: "Perfis de acesso", permissions: ["Roles:view"], icon: ShieldCheck },
    { to: "/users", label: "Usuários", permissions: ["Users:view"], icon: Users },
  ]},
];

function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { logout, can } = useAuth();
  const canUse = can("Assistants:use");
  const canCreate = can("Assistants:create");
  const canManage = can("Assistants:manage");
  const canAudit = can("Assistants:audit");
  const anyAssistantAccess = ASSISTANT_PERMISSIONS.some(can);
  // Mesma regra da página: quem vê o quê vem de agentSections.ts.
  const screens = useAgentScreens(anyAssistantAccess);
  const agentItems: NavigationItem[] = visibleSections({ canUse, canCreate, canManage, canAudit, newScreens: screens.newScreens })
    .map((section) => ({ to: section.path, label: section.label, permissions: [], icon: section.icon, end: section.id === "catalogo" }));
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const toggleCollapsed = () => {
    setCollapsed((current) => {
      const next = !current;
      try { window.localStorage.setItem(AI_GROUP_COLLAPSED_KEY, next ? "1" : "0"); } catch { /* sem armazenamento: só nesta tela */ }
      return next;
    });
  };
  return (
    <aside id="primary-navigation" className={`sidebar${open ? " sidebar--open" : ""}`} aria-label="Navegação principal">
      <div className="sidebar-brand">
        <BrandMark />
        <IconButton className="sidebar-close" label="Fechar navegação" icon={<X size={20} aria-hidden="true" />} onClick={onClose} />
      </div>
      <nav className="sidebar-nav">
        {navigationGroups.map((group) => {
          const allowedItems = [
            ...group.items.filter((item) => item.permissions.some(can)),
            ...(group.agentPages ? agentItems : []),
          ];
          if (!allowedItems.length) return null;
          const isClosed = Boolean(group.collapsible && collapsed);
          const listId = `nav-group-${group.label.normalize("NFD").replace(/[^a-zA-Z]+/g, "-").toLowerCase()}`;
          return (
            <div className="nav-group" key={group.label}>
              {group.collapsible ? (
                <button
                  type="button"
                  className="nav-group-label nav-group-toggle"
                  aria-expanded={!isClosed}
                  aria-controls={listId}
                  onClick={toggleCollapsed}
                >
                  <span>{group.label}</span>
                  <ChevronDown size={14} aria-hidden="true" className="nav-group-chevron" />
                </button>
              ) : (
                <span className="nav-group-label">{group.label}</span>
              )}
              <div id={listId} hidden={isClosed}>
              {allowedItems.map(({ to, label, icon: Icon, end }) => (
                <NavLink key={to} to={to} end={end} onClick={onClose} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
                  <span className="nav-icon"><Icon size={18} strokeWidth={1.8} /></span>
                  <span>{label}</span>
                </NavLink>
              ))}
              </div>
            </div>
          );
        })}
      </nav>
      <div className="sidebar-footer">
        <div className="system-indicator">
          <span className="status-dot" aria-hidden="true" />
          <div><strong>SAVANNAZ Lion</strong><small>Sessão conectada</small></div>
        </div>
        <Button variant="ghost" onClick={() => void logout()} className="sidebar-logout"><LogOut size={17} aria-hidden="true" /><span>Sair</span></Button>
      </div>
    </aside>
  );
}

export default Sidebar;
