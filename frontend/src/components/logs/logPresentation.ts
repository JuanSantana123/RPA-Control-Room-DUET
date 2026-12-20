// ============================================================
// SAVANNAZ CORE - LOGS - APRESENTAÇÃO
// ============================================================
//
// Responsabilidade:
// - transformar dados técnicos de um SystemLog em informações
//   mais claras para leitura humana;
// - definir labels contextuais para ator, recurso e status;
// - manter LogsPanel livre de regras específicas de eventos.
//
// Este módulo NÃO:
// - renderiza componentes React;
// - altera o conteúdo original do log;
// - executa chamadas HTTP;
// - conhece estilos visuais.
// ============================================================

import type { SystemLog } from "../../types/logs";
import { t } from "../../i18n/index.ts";
import { recordedText } from "../../i18n/server.ts";

export interface LogPresentation {
    headline: string;
    detail?: string;
    actorLabel: string;
    resourceLabel: string;
    statusLabel?: string;
}


/**
 * Converte os status técnicos do backend para labels legíveis.
 *
 * Valores desconhecidos são preservados para não esconder
 * informações futuras adicionadas pelo backend.
 */
function getStatusLabel(status?: string | null): string | undefined {
    if (!status) {
        return undefined;
    }

    switch (status.toLowerCase()) {
        case "success":
            return t("Sucesso");

        case "error":
        case "failed":
        case "failure":
            return t("Falha");

        case "warning":
            return t("Atenção");

        case "stopped":
        case "cancelled":
        case "canceled":
            return t("Interrompida");

        case "running":
            return t("Em execução");

        case "queued":
            return t("Na fila");

        case "reconciled":
            return t("Reconciliada");

        case "ready":
            return t("Pronto");

        // Auditoria de ações: "aceita" indica que o servidor aceitou
        // a solicitação, não que uma execução terminou.
        case "accepted":
            return t("Aceita");

        case "denied":
            return t("Negada");

        case "rejected":
            return t("Recusada");

        default:
            return status;
    }
}


/**
 * Define como o recurso afetado deve ser apresentado.
 *
 * Exemplo:
 *
 * resource_type = "user"
 * resource_name = "vm1"
 *
 * Resultado:
 *
 * "usuário afetado: vm1"
 */
function getResourceLabel(resourceType?: string | null): string {
    switch (resourceType?.toLowerCase()) {
        case "user":
            return t("usuário afetado");

        case "agent":
            return t("Agent afetado");

        case "robot":
            return t("robô afetado");

        case "library":
            return t("biblioteca afetada");

        case "project":
        case "automation_project":
            return t("projeto afetado");

        case "template":
            return t("Template afetado");

        case "role":
            return t("Role afetada");

        default:
            return t("recurso afetado");
    }
}


/**
 * Extrai somente a transição de Roles da mensagem atualmente
 * emitida pelo backend.
 *
 * Entrada:
 *
 * "Roles do usuário alteradas: Desenvolvedor -> Administrador"
 *
 * Saída:
 *
 * "Desenvolvedor → Administrador"
 */
function extractRolesTransition(message: string): string | undefined {
    const transition = message.replace(
        /^Roles do usuário alteradas:\s*/i,
        "",
    );

    if (transition === message) {
        return undefined;
    }

    return transition.replace(/\s*->\s*/g, " → ");
}


/**
 * Monta a apresentação humana de um registro.
 *
 * Eventos conhecidos podem receber uma descrição contextual.
 * Eventos ainda não conhecidos continuam exibindo a mensagem
 * original do backend sem perda de informação.
 */
export function getLogPresentation(log: SystemLog): LogPresentation {
    const actor = log.actor_username;
    const resource = log.resource_name;

    const basePresentation: LogPresentation = {
        headline: recordedText(log.message),
        actorLabel: t("executado por"),
        resourceLabel: getResourceLabel(log.resource_type),
        statusLabel: getStatusLabel(log.status),
    };

    switch (log.event) {
        case "user.roles.changed": {
            if (!actor || !resource) {
                return basePresentation;
            }

            return {
                ...basePresentation,

                headline: t("{actor} alterou as Roles de {resource}", { actor, resource }),

                detail: extractRolesTransition(log.message),
            };
        }

        case "user.disabled": {
            if (!actor || !resource) {
                return basePresentation;
            }

            return {
                ...basePresentation,

                headline: t("{actor} desativou o usuário {resource}", { actor, resource }),
            };
        }

        case "user.enabled": {
            if (!actor || !resource) {
                return basePresentation;
            }

            return {
                ...basePresentation,

                headline: t("{actor} ativou o usuário {resource}", { actor, resource }),
            };
        }

        case "user.password.changed": {
            if (!actor || !resource) {
                return basePresentation;
            }

            return {
                ...basePresentation,

                headline: t("{actor} alterou a senha de {resource}", { actor, resource }),
            };
        }

        default:
            return basePresentation;
    }
}