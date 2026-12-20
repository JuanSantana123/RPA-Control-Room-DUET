// Mapa do menu: grupos, páginas e permissões. O menu da esquerda, o
// caminho no topo e a busca (Ctrl+K) leem daqui, então mostram a mesma
// lista. A autoridade continua sendo o servidor.
import {
  Bot, CalendarClock, FileText, History, KeyRound, LayoutDashboard, LayoutTemplate, Library,
  Monitor, PlayCircle, Settings, ShieldCheck, Sparkles, Users, Variable, Workflow, Wrench, type LucideIcon,
} from "lucide-react";
import { t } from "../../i18n/index.ts";

export interface NavigationItem {
  to: string;
  label: string;
  permissions: string[];
  icon: LucideIcon;
  end?: boolean;
  /** Páginas internas: aparecem na busca e no caminho, não no menu. */
  children?: NavigationItem[];
}

export interface NavigationGroup {
  id: string;
  /** Vazio: itens soltos no alto do menu. */
  label: string;
  items: NavigationItem[];
  /** Acrescenta as páginas dos Agentes que a pessoa pode ver. */
  agentPages?: boolean;
}

export interface NavigationTree {
  groups: NavigationGroup[];
  /** Página de configurações de IA, fixa no rodapé do menu. */
  settings: NavigationItem | null;
}

const navigationGroups: NavigationGroup[] = [
  { id: "inicio", label: "", items: [
    { to: "/", get label() { return t("Visão geral"); }, permissions: ["Dashboard:view"], icon: LayoutDashboard, end: true },
  ]},
  { id: "automacao", get label() { return t("Automação"); }, items: [
    { to: "/automations", get label() { return t("Automações"); }, permissions: ["Development:view", "Robots:view", "Libraries:view"], icon: Workflow, children: [
      { to: "/automations/build", get label() { return t("Desenvolvimento"); }, permissions: ["Development:view"], icon: Wrench },
      { to: "/automations/catalog/robots", get label() { return t("Robôs"); }, permissions: ["Robots:view"], icon: Bot },
      { to: "/automations/catalog/libraries", get label() { return t("Bibliotecas"); }, permissions: ["Libraries:view"], icon: Library },
    ]},
    { to: "/templates", get label() { return t("Templates"); }, permissions: ["Templates:view"], icon: LayoutTemplate },
    { to: "/schedules", get label() { return t("Agendamentos"); }, permissions: ["Schedules:view"], icon: CalendarClock },
    { to: "/devices", get label() { return t("Dispositivos"); }, permissions: ["Agents:view"], icon: Monitor },
  ]},
  { id: "ia", get label() { return t("Inteligência artificial"); }, agentPages: true, items: [
    { to: "/baboon/mcp", label: "MCP", permissions: ["MCP:access", "MCP:manage", "MCP:audit"], icon: Sparkles },
  ]},
  { id: "monitoramento", get label() { return t("Monitoramento"); }, items: [
    { to: "/executions", get label() { return t("Execuções"); }, permissions: ["Executions:view"], icon: PlayCircle },
    { to: "/history", get label() { return t("Histórico"); }, permissions: ["History:view"], icon: History },
    { to: "/logs", get label() { return t("Logs do sistema"); }, permissions: ["Logs:view"], icon: FileText },
  ]},
  { id: "administracao", get label() { return t("Administração"); }, items: [
    { to: "/variables", get label() { return t("Variáveis"); }, permissions: ["Variables:view"], icon: Variable },
    { to: "/vault", get label() { return t("Credenciais"); }, permissions: ["Vault:view"], icon: KeyRound },
    { to: "/roles", get label() { return t("Perfis de acesso"); }, permissions: ["Roles:view"], icon: ShieldCheck },
    { to: "/users", get label() { return t("Usuários"); }, permissions: ["Users:view"], icon: Users },
    { to: "/settings", get label() { return t("Configurações"); }, permissions: ["Settings:view"], icon: Settings },
  ]},
];

/** Só os grupos e páginas que a pessoa pode abrir. */
export function allowedNavigation(
  can: (permission: string) => boolean,
  agentItems: NavigationItem[],
  settings: NavigationItem | null,
): NavigationTree {
  const allowed = (item: NavigationItem) => item.permissions.some(can);
  const groups = navigationGroups
    .map((group) => ({
      ...group,
      items: [
        ...(group.agentPages ? agentItems : []),
        ...group.items.filter(allowed).map((item) => ({ ...item, children: item.children?.filter(allowed) })),
      ],
    }))
    .filter((group) => group.items.length > 0);
  return { groups, settings };
}

export function matchesPath(item: NavigationItem, pathname: string): boolean {
  return pathname === item.to || (!item.end && pathname.startsWith(`${item.to}/`));
}

/** Nomes do caminho no topo, do grupo até a página aberta. */
export function navigationTrail(tree: NavigationTree, pathname: string): string[] {
  for (const group of tree.groups) {
    const item = group.items.find((entry) => matchesPath(entry, pathname));
    if (!item) continue;
    const child = item.children?.find((entry) => matchesPath(entry, pathname));
    return [group.label, item.label, child?.label ?? ""].filter(Boolean);
  }
  return tree.settings && matchesPath(tree.settings, pathname) ? [t("Inteligência artificial"), tree.settings.label] : [];
}

export interface PageEntry { item: NavigationItem; group: string }

/** Lista corrida de páginas, para a busca. */
export function listPages(tree: NavigationTree): PageEntry[] {
  const pages = tree.groups.flatMap((group) => group.items.flatMap((item) => [
    { item, group: group.label },
    ...(item.children ?? []).map((child) => ({ item: child, group: `${group.label} / ${item.label}` })),
  ]));
  return tree.settings ? [...pages, { item: tree.settings, group: t("Inteligência artificial") }] : pages;
}
