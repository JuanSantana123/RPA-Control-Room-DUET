import { NavLink } from "react-router-dom";
import { useAuth } from "../../context/useAuth";
import { LayoutDashboard, Monitor, Workflow, PlayCircle, History, CalendarClock, KeyRound, ShieldCheck, Users, FileText, LayoutTemplate, LogOut, MessagesSquare, Sparkles, Variable, X, type LucideIcon } from "lucide-react";
import { BrandMark } from "../brand/BrandMark";
import { Button, IconButton } from "../ui/Button";

interface NavigationItem {
  to: string;
  label: string;
  permissions: string[];
  icon: LucideIcon;
  end?: boolean;
}

const navigationGroups: Array<{ label: string; items: NavigationItem[] }> = [
  { label: "Automação", items: [
    { to: "/", label: "Visão geral", permissions: ["Dashboard:view"], icon: LayoutDashboard, end: true },
    { to: "/automations", label: "Automações", permissions: ["Development:view", "Robots:view", "Libraries:view"], icon: Workflow },
    { to: "/templates", label: "Templates", permissions: ["Templates:view"], icon: LayoutTemplate },
    { to: "/schedules", label: "Agendamentos", permissions: ["Schedules:view"], icon: CalendarClock },
  ]},
  { label: "Operações", items: [
    { to: "/agents", label: "Dispositivos", permissions: ["Agents:view"], icon: Monitor },
    { to: "/executions", label: "Execuções", permissions: ["Executions:view"], icon: PlayCircle },
    { to: "/history", label: "Histórico", permissions: ["History:view"], icon: History },
    { to: "/logs", label: "Logs do sistema", permissions: ["Logs:view"], icon: FileText },
  ]},
  // Baboon reúne a IA do Lion (hoje o MCP; depois chatbots e modelos).
  { label: "Inteligência artificial", items: [
    { to: "/baboon/mcp", label: "MCP", permissions: ["MCP:access", "MCP:manage", "MCP:audit"], icon: Sparkles },
    { to: "/baboon/assistentes", label: "Assistentes", permissions: ["Assistants:use", "Assistants:create", "Assistants:manage", "Assistants:audit"], icon: MessagesSquare },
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
  return (
    <aside id="primary-navigation" className={`sidebar${open ? " sidebar--open" : ""}`} aria-label="Navegação principal">
      <div className="sidebar-brand">
        <BrandMark />
        <IconButton className="sidebar-close" label="Fechar navegação" icon={<X size={20} aria-hidden="true" />} onClick={onClose} />
      </div>
      <nav className="sidebar-nav">
        {navigationGroups.map((group) => {
          const allowedItems = group.items.filter((item) => item.permissions.some(can));
          if (!allowedItems.length) return null;
          return (
            <div className="nav-group" key={group.label}>
              <span className="nav-group-label">{group.label}</span>
              {allowedItems.map(({ to, label, icon: Icon, end }) => (
                <NavLink key={to} to={to} end={end} onClick={onClose} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
                  <span className="nav-icon"><Icon size={18} strokeWidth={1.8} /></span>
                  <span>{label}</span>
                </NavLink>
              ))}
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
