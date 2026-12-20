import { intlLocale } from "../i18n/index.ts";
import { t } from "../i18n/index.ts";

// ============================================================
// SAVANNAZ CORE - EXECUTIONS - FORMATTERS
// ============================================================
//
// Funções puras de apresentação utilizadas pelo domínio
// de Execuções.
//
// Responsabilidade:
// - calcular a duração apresentada de uma execução;
// - formatar datas para pt-BR;
// - converter status técnicos para labels da interface.
//
// Este módulo NÃO:
// - acessa API;
// - possui estado React;
// - executa ações;
// - renderiza componentes.
//
// As regras abaixo foram extraídas de Executions.tsx sem
// alteração de comportamento.
// ============================================================


/**
 * Calcula a duração entre o início e o fim de uma execução.
 *
 * Quando a execução ainda não terminou, utiliza o horário
 * atual, preservando o comportamento existente da página.
 *
 * @param inicio Data/hora inicial recebida da API.
 * @param fim Data/hora final ou null para execução em andamento.
 * @param agora Horário atual do servidor. Nulo quando ele é desconhecido.
 */
export function calcularDuracao(
    inicio: string | null,
    fim: string | null,
    agora: number | null = Date.now()
): string {

    if (!inicio || (!fim && agora === null)) {
        return "-";
    }


    const dataInicio =
        new Date(inicio);


    const dataFim =
        fim
            ? new Date(fim)
            : new Date(agora ?? Date.now());


    const diferenca =
        Math.floor(
            (
                dataFim.getTime() -
                dataInicio.getTime()
            ) / 1000
        );


    if (diferenca < 0) {
        return "-";
    }


    const horas =
        Math.floor(
            diferenca / 3600
        );


    const minutos =
        Math.floor(
            (diferenca % 3600) / 60
        );


    const segundos =
        diferenca % 60;


    if (horas > 0) {

        return (
            `${horas}h ${minutos}m ${segundos}s`
        );
    }


    if (minutos > 0) {

        return (
            `${minutos}m ${segundos}s`
        );
    }


    return `${segundos}s`;
}


/**
 * Formata uma data da API usando o locale pt-BR.
 *
 * @param data Data/hora recebida da API.
 */
export function formatarData(
    data: string | null
): string {

    if (!data) {
        return "-";
    }


    return new Date(
        data
    ).toLocaleString(
        intlLocale()
    );
}


/**
 * Converte o status técnico da execução para o texto
 * apresentado na interface.
 *
 * Status desconhecidos continuam sendo apresentados
 * literalmente, preservando o fallback atual.
 *
 * @param status Status retornado pelo backend.
 */
export function formatarStatus(
    status: string
): string {

    switch (status) {

        case "success":
            return t("Sucesso");


        case "error":
            return t("Erro");


        case "stopped":
            return t("Parado");


        case "running":
            return t("Executando");


        case "queued":
            return t("Na fila");


        case "cancelled":
            return t("Cancelado");


        default:
            return (
                status ||
                t("Desconhecido")
            );
    }
}


export function calcularTempoDeFila(queuedAt: string | null, agora: number | null = Date.now()): {
    seconds: number;
    label: string;
} {
    if (!queuedAt || agora === null) {
        return { seconds: 0, label: t("Aguardando despacho") };
    }

    const timestamp = new Date(queuedAt).getTime();
    if (!Number.isFinite(timestamp)) {
        return { seconds: 0, label: t("Aguardando despacho") };
    }

    const seconds = Math.max(0, Math.floor((agora - timestamp) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);

    if (hours > 0) {
        return { seconds, label: t("{hours}h {minutes}min na fila", { hours, minutes }) };
    }

    if (minutes > 0) {
        return { seconds, label: t("{minutes}min na fila", { minutes }) };
    }

    return { seconds, label: t("Menos de 1min na fila") };
}


export function formatarPrioridade(priority: string): string {
    switch (priority) {
        case "urgent": return t("Urgente");
        case "high": return t("Alta");
        case "low": return t("Baixa");
        default: return t("Normal");
    }
}
