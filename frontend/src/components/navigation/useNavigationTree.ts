import { useMemo } from "react";
import { useAuth } from "../../context/useAuth";
import { useAgentScreens } from "../../hooks/baboon/useAgentScreens";
import { AGENT_PERMISSIONS, agentAccess, visibleSections } from "../baboon/assistants/agentSections";
import { allowedNavigation, type NavigationItem, type NavigationTree } from "./navigationModel";

/** Páginas que a pessoa pode abrir. Lido uma vez só, no MainLayout. */
export function useNavigationTree(): NavigationTree {
  const { can } = useAuth();
  // Mesma regra da página: quem vê o quê vem de agentSections.ts.
  const { newScreens } = useAgentScreens(AGENT_PERMISSIONS.some(can));
  return useMemo(() => {
    const pages: NavigationItem[] = [];
    let settings: NavigationItem | null = null;
    for (const section of visibleSections(agentAccess(can, newScreens))) {
      const item = { to: section.path, label: section.label, permissions: [], icon: section.icon, end: section.id === "catalogo" };
      if (section.id === "configuracoes") settings = item;
      else pages.push(item);
    }
    return allowedNavigation(can, pages, settings);
  }, [can, newScreens]);
}
