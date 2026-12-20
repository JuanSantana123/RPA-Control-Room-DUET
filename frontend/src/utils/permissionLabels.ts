import { t } from "../i18n/index.ts";

/** Nome da área da permissão no idioma da tela. O código continua sendo o do servidor. */
export function permissionResourceLabel(resource: string): string {
  switch (resource) {
    case "Agents": return t("Dispositivos");
    case "Executions": return t("Execuções");
    case "History": return t("Histórico");
    case "Robots": return t("Robôs");
    case "Dashboard": return t("Visão geral");
    case "Logs": return t("Logs do sistema");
    case "Schedules": return t("Agendamentos");
    case "Users": return t("Usuários");
    case "Roles": return t("Perfis de acesso");
    case "Vault": return t("Cofre");
    case "DeviceCredentials": return t("Credenciais dos dispositivos");
    case "Vault - Control Room": return t("Chave mestra do Cofre");
    case "Development": return t("Desenvolvimento");
    case "Libraries": return t("Bibliotecas");
    case "Templates": return t("Templates");
    case "API": return t("API");
    case "MCP": return t("MCP do Lion");
    case "Assistants": return t("Agentes de IA");
    case "AITools": return t("Ferramentas de IA");
    case "AIConnections": return t("Conexões de IA");
    case "Variables": return t("Variáveis");
    case "Settings": return t("Configurações");
    default: return resource;
  }
}

/** Nome da ação da permissão no idioma da tela. */
export function permissionActionLabel(action: string): string {
  switch (action) {
    case "view": return t("Ver");
    case "create": return t("Criar");
    case "edit": return t("Editar");
    case "delete": return t("Excluir");
    case "bootstrap": return t("Gerar instalador");
    case "execute": return t("Executar");
    case "stop": return t("Parar");
    case "cancel": return t("Cancelar na fila");
    case "use": return t("Usar");
    case "export_master_key": return t("Exportar chave mestra");
    case "import_master_key": return t("Importar chave mestra");
    case "trash_view": return t("Ver a lixeira");
    case "restore": return t("Restaurar da lixeira");
    case "permanent_delete": return t("Excluir para sempre");
    case "checkout": return t("Reservar para editar");
    case "force_checkout_release": return t("Liberar reserva de outra pessoa");
    case "move_stage": return t("Mover de etapa");
    case "publish": return t("Publicar");
    case "set_current": return t("Definir versão atual");
    case "download": return t("Baixar");
    case "access": return t("Acessar");
    case "manage": return t("Gerenciar");
    case "audit": return t("Ver auditoria");
    case "act": return t("Usar agentes que agem");
    case "reveal": return t("Revelar valor secreto");
    default: return action;
  }
}

/** "Robots:view" como a pessoa lê: "Robôs: Ver". */
export function permissionLabel(code: string): string {
  const cut = code.lastIndexOf(":");
  if (cut < 0) return code;
  return `${permissionResourceLabel(code.slice(0, cut))}: ${permissionActionLabel(code.slice(cut + 1))}`;
}
