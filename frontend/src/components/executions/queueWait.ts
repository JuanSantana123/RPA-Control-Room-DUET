import type { Execution, ExecutionQueueWait } from "../../types/executions";
import { t } from "../../i18n/index.ts";

const TEXTOS: Record<ExecutionQueueWait["reason"], string> = {
  get agent_offline() { return t("Máquina offline. Começa quando ela voltar."); },
  get agent_maintenance() { return t("Máquina em manutenção. Começa quando for liberada."); },
  get agent_workload_role() { return t("Esta máquina não aceita robôs. Reveja a Função do dispositivo."); },
  get agent_unreachable() { return t("O Cheetah não respondeu. Nova tentativa em instantes."); },
  get agent_status_http_error() { return t("O Cheetah respondeu com erro. Nova tentativa em instantes."); },
  get agent_invalid_json() { return t("O Cheetah respondeu de forma inesperada. Nova tentativa em instantes."); },
  get agent_busy() { return t("Máquina ocupada."); },
  get agent_reserved() { return t("Máquina ocupada."); },
  get unknown() { return t("Aguardando a máquina ficar disponível."); },
};

/** Execução já encerrada aqui que a máquina ainda segura. */
export function execucaoPresa(execution: Execution): number | null {
  const wait = execution.status === "queued" ? execution.queue_wait : null;
  return wait && !wait.execution_active ? wait.execution_id : null;
}

/** Motivo da espera e a regra da fila: cada execução pertence ao dispositivo escolhido. */
export function explicarEspera(wait: ExecutionQueueWait | null | undefined, dispositivo: string | null | undefined): string {
  const motivo = wait ? descreverEspera(wait) : TEXTOS.unknown;
  if (!dispositivo) return motivo;
  return t("{motivo} Esta execução foi enviada para {dispositivo} e só roda nele, mesmo que outro dispositivo esteja livre.", { motivo, dispositivo });
}

export function descreverEspera(wait: ExecutionQueueWait): string {
  if (wait.reason !== "agent_busy" && wait.reason !== "agent_reserved") {
    return TEXTOS[wait.reason];
  }
  if (wait.execution_id === null) {
    return t("Máquina ocupada por uma execução não identificada. Se persistir, reinicie o serviço do Cheetah.");
  }
  return wait.execution_active
    ? t("Máquina ocupada pela execução #{execution_id}.", { execution_id: wait.execution_id })
    : t("A máquina ainda segura a execução #{execution_id}, já encerrada aqui.", { execution_id: wait.execution_id });
}
