import type { Execution, ExecutionQueueWait } from "../../types/executions";

const TEXTOS: Record<ExecutionQueueWait["reason"], string> = {
  agent_offline: "Máquina offline. Começa quando ela voltar.",
  agent_maintenance: "Máquina em manutenção. Começa quando for liberada.",
  agent_workload_role: "Esta máquina não aceita robôs. Reveja a Função do dispositivo.",
  agent_unreachable: "O Cheetah não respondeu. Nova tentativa em instantes.",
  agent_status_http_error: "O Cheetah respondeu com erro. Nova tentativa em instantes.",
  agent_invalid_json: "O Cheetah respondeu de forma inesperada. Nova tentativa em instantes.",
  agent_busy: "Máquina ocupada.",
  agent_reserved: "Máquina ocupada.",
  unknown: "Aguardando a máquina ficar disponível.",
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
  return `${motivo} Esta execução foi enviada para ${dispositivo} e só roda nele, mesmo que outro dispositivo esteja livre.`;
}

export function descreverEspera(wait: ExecutionQueueWait): string {
  if (wait.reason !== "agent_busy" && wait.reason !== "agent_reserved") {
    return TEXTOS[wait.reason];
  }
  if (wait.execution_id === null) {
    return "Máquina ocupada por uma execução não identificada. Se persistir, reinicie o serviço do Cheetah.";
  }
  return wait.execution_active
    ? `Máquina ocupada pela execução #${wait.execution_id}.`
    : `A máquina ainda segura a execução #${wait.execution_id}, já encerrada aqui.`;
}
