import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { ChevronDown, X } from "lucide-react";
import { BrandMark } from "../brand/BrandMark";
import { IconButton } from "../ui/Button";
import { matchesPath, type NavigationItem, type NavigationTree } from "./navigationModel";
import { SidebarUserMenu } from "./SidebarUserMenu";
import { t } from "../../i18n/index.ts";

const CLOSED_GROUPS_KEY = "savannaz.nav.grupos.fechados";
/** Chave antiga, de quando só o grupo de IA fechava. */
const LEGACY_AI_CLOSED_KEY = "savannaz.nav.ia.fechado";

function readClosedGroups(): string[] {
  try {
    const saved = window.localStorage.getItem(CLOSED_GROUPS_KEY);
    if (saved === null) return window.localStorage.getItem(LEGACY_AI_CLOSED_KEY) === "1" ? ["ia"] : [];
    const parsed: unknown = JSON.parse(saved);
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

function SidebarLink({ item, rail, onClose }: { item: NavigationItem; rail: boolean; onClose: () => void }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      end={item.end}
      title={rail ? item.label : undefined}
      onClick={onClose}
      className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}
    >
      <span className="nav-icon"><Icon size={18} strokeWidth={1.8} aria-hidden="true" /></span>
      <span className="nav-label">{item.label}</span>
    </NavLink>
  );
}

interface SidebarProps {
  tree: NavigationTree;
  open: boolean;
  /** Menu encolhido: só ícones, com o nome na dica. */
  rail: boolean;
  onClose: () => void;
}

function Sidebar({ tree, open, rail, onClose }: SidebarProps) {
  const { pathname } = useLocation();
  const [closedGroups, setClosedGroups] = useState(readClosedGroups);

  const toggleGroup = (id: string) => {
    const next = closedGroups.includes(id) ? closedGroups.filter((item) => item !== id) : [...closedGroups, id];
    setClosedGroups(next);
    try { window.localStorage.setItem(CLOSED_GROUPS_KEY, JSON.stringify(next)); } catch { /* sem armazenamento: só nesta tela */ }
  };

  return (
    <aside id="primary-navigation" className={`sidebar${open ? " sidebar--open" : ""}`} aria-label={t("Navegação principal")}>
      <div className="sidebar-brand">
        <BrandMark />
        <IconButton className="sidebar-close" label={t("Fechar navegação")} icon={<X size={20} aria-hidden="true" />} onClick={onClose} />
      </div>
      <nav className="sidebar-nav" aria-label={t("Páginas")}>
        {tree.groups.map((group) => {
          // Encolhido não há título para reabrir o grupo: mostra todos.
          const isClosed = Boolean(group.label) && !rail && closedGroups.includes(group.id);
          const listId = `nav-group-${group.id}`;
          const hasActive = group.items.some((item) => matchesPath(item, pathname));
          return (
            <div className="nav-group" key={group.id}>
              {group.label && !rail && (
                <button
                  type="button"
                  className={`nav-group-label nav-group-toggle${isClosed && hasActive ? " has-active" : ""}`}
                  aria-expanded={!isClosed}
                  aria-controls={listId}
                  onClick={() => toggleGroup(group.id)}
                >
                  <span>{group.label}</span>
                  <ChevronDown size={14} aria-hidden="true" className="nav-group-chevron" />
                </button>
              )}
              <div id={listId} hidden={isClosed}>
                {group.items.map((item) => <SidebarLink key={item.to} item={item} rail={rail} onClose={onClose} />)}
              </div>
            </div>
          );
        })}
      </nav>
      <div className="sidebar-footer">
        {tree.settings && <SidebarLink item={tree.settings} rail={rail} onClose={onClose} />}
        <SidebarUserMenu rail={rail} />
      </div>
    </aside>
  );
}

export default Sidebar;
