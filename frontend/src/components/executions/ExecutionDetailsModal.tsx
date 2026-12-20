import { AlertTriangle, CircleStop, Copy, ListOrdered, Unlock, X } from "lucide-react";
import { createPortal } from "react-dom";

import { useInteraction } from "../../context/useInteraction";
import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { Execution } from "../../types/executions";
import { calcularDuracao, calcularTempoDeFila, formatarData, formatarPrioridade } from "../../utils/executionFormatters";
import { Button, IconButton } from "../ui/Button";
import PremiumSelect from "../ui/PremiumSelect";
import ExecutionStatusBadge from "./ExecutionStatusBadge";
import ExecutionTimeline from "./ExecutionTimeline";
import { execucaoPresa, explicarEspera } from "./queueWait";
import { t } from "../../i18n/index.ts";
import { recordedText } from "../../i18n/server.ts";

interface ExecutionDetailsModalProps {
  execution: Execution;
  stopping: boolean;
  cancelling: boolean;
  updatingPriority: boolean;
  queueWarningSeconds: number;
  canStop: boolean;
  canCancel: boolean;
  canUpdatePriority: boolean;
  onClose: () => void;
  onStopExecution: (executionId: number, agentId: string) => void | Promise<void>;
  releasing: boolean;
  onReleaseMachine: (executionId: number, agentId: string) => void | Promise<void>;
  onCancelExecution: (executionId: number) => void | Promise<void>;
  onUpdatePriority: (executionId: number, priority: Execution["priority"]) => void | Promise<void>;
  /** Relógio do servidor. Sem ele, vale o do navegador; nulo quando é desconhecido. */
  now?: number | null;
  /** Por que as ações estão suspensas. Nulo: liberadas. */
  actionsBlockedReason?: string | null;
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="execution-detail-card">
      <span>{label}</span>
      <strong title={value}>{value || "-"}</strong>
    </div>
  );
}

export default function ExecutionDetailsModal({
  execution,
  stopping,
  cancelling,
  updatingPriority,
  queueWarningSeconds,
  canStop,
  canCancel,
  canUpdatePriority,
  onClose,
  onStopExecution,
  releasing,
  onReleaseMachine,
  onCancelExecution,
  onUpdatePriority,
  now,
  actionsBlockedReason = null,
}: ExecutionDetailsModalProps) {
  const { notify } = useInteraction();
  const blocked = actionsBlockedReason !== null;
  const busy = stopping || cancelling || updatingPriority || releasing;
  const paraLiberar = execution.status === "running" ? execution.id : execucaoPresa(execution);
  const dialogRef = useDialogFocus<HTMLDivElement>({ open: true, onClose, closeOnEscape: !busy });
  const queueWait = calcularTempoDeFila(execution.queued_at, now);
  const queueDelayed = execution.status === "queued" && queueWait.seconds > queueWarningSeconds;

  const copyDiagnostics = async () => {
    const summary = [
      t("Execução: #{id}", { id: execution.id }),
      t("Status: {status}", { status: execution.status }),
      t("Robô: {robot_name}", { robot_name: execution.robot_name }),
      t("Dispositivo: {name} ({id})", { name: execution.agent_name, id: execution.agent_id }),
      `PID: ${execution.pid ?? t("não informado")}`,
      t("Início: {started_at}", { started_at: execution.started_at ?? t("não iniciado") }),
      t("Fim: {finished_at}", { finished_at: execution.finished_at ?? t("não concluído") }),
      execution.schedule_run_id ? t("Ocorrência: {schedule_run_id}", { schedule_run_id: execution.schedule_run_id }) : "",
      execution.status === "queued" ? t("Prioridade: {priority}", { priority: formatarPrioridade(execution.priority) }) : "",
      execution.status === "queued" ? t("Posição no dispositivo: {queue_position}", { queue_position: execution.queue_position ?? "calculando" }) : "",
      execution.status === "queued" ? t("Entrada na fila: {queued_at}", { queued_at: execution.queued_at ?? t("não informada") }) : "",
    ].filter(Boolean).join("\n");

    try {
      await navigator.clipboard.writeText(summary);
      notify({ tone: "success", title: t("Resumo copiado"), message: t("Os identificadores operacionais estão prontos para compartilhar com o suporte.") });
    } catch {
      notify({ tone: "danger", title: t("Não foi possível copiar"), message: t("Seu navegador bloqueou o acesso à área de transferência.") });
    }
  };

  return createPortal(
    <div className="execution-modal-overlay ui-modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !busy) onClose();
    }}>
      <div ref={dialogRef} className="execution-modal ui-modal-surface" role="dialog" aria-modal="true"
        aria-labelledby="execution-details-title" aria-describedby="execution-details-description" tabIndex={-1}>
        <header className="execution-modal-header ui-modal-header">
          <div className="execution-modal-heading">
            <span className="page-eyebrow">{t("CENTRAL DA EXECUÇÃO")}</span>
            <div className="execution-modal-title-row">
              <h2 id="execution-details-title">{t("Execução #{id}", { id: execution.id })}</h2>
              <ExecutionStatusBadge status={execution.status} />
            </div>
            <p id="execution-details-description">{t("{robot_name} em {agent_name}", { robot_name: execution.robot_name, agent_name: execution.agent_name })}</p>
          </div>
          <IconButton data-autofocus label={t("Fechar detalhes da execução")} icon={<X size={18} aria-hidden="true" />}
            disabled={busy} onClick={onClose} />
        </header>

        <div className="execution-modal-body">
          <ExecutionTimeline execution={execution} />

          <div className="execution-detail-grid">
            <Detail label={t("Origem")} value={execution.source_type === "development" ? t("Desenvolvimento") : execution.schedule_id ? `Agendamento #${execution.schedule_id}` : t("Execução manual")} />
            <Detail label={t("Versão do robô")} value={execution.robot_version ? `v${execution.robot_version}` : t("Não informada")} />
            <Detail label={t("Usuário")} value={execution.user_name || execution.username || t("Usuário desconhecido")} />
            <Detail label="PID" value={String(execution.pid ?? t("Não iniciado"))} />
            <Detail label={t("Início")} value={formatarData(execution.started_at)} />
            <Detail label={t("Duração")} value={calcularDuracao(execution.started_at, execution.finished_at, now)} />
          </div>

          {execution.status === "queued" && (
            <section className={`execution-detail-section execution-queue-panel${queueDelayed ? " execution-queue-panel--warning" : ""}`}
              aria-labelledby="execution-queue-title">
              <div className="execution-queue-panel__heading">
                <div>
                  <span className="execution-detail-label" id="execution-queue-title">{t("Gestão da fila")}</span>
                  <strong>
                    <ListOrdered size={16} aria-hidden="true" />
                    {execution.queue_position ? t("{queue_position}ª posição neste dispositivo", { queue_position: execution.queue_position }) : t("Posição sendo calculada")}
                  </strong>
                  {execution.queue_wait && (
                    <p className="execution-queue-reason">{explicarEspera(execution.queue_wait, execution.agent_name)}</p>
                  )}
                  <p>{t("{label}. A prioridade pode ser ajustada até o início da execução.", { label: queueWait.label })}</p>
                </div>
                {queueDelayed && (
                  <span className="execution-queue-attention">
                    <AlertTriangle size={15} aria-hidden="true" /> {t("Requer atenção")}
                  </span>
                )}
              </div>
              {canUpdatePriority ? <div className="execution-queue-priority-field">
                <label htmlFor={`execution-priority-${execution.id}`}>{t("Prioridade operacional")}</label>
                <PremiumSelect
                  id={`execution-priority-${execution.id}`}
                  value={execution.priority}
                  disabled={updatingPriority || blocked}
                  onChange={(event) => void onUpdatePriority(execution.id, event.target.value as Execution["priority"])}
                >
                  <option value="low">{t("Baixa — pode aguardar")}</option>
                  <option value="normal">{t("Normal — ordem padrão")}</option>
                  <option value="high">{t("Alta — atendimento prioritário")}</option>
                  <option value="urgent">{t("Urgente — incidente crítico")}</option>
                </PremiumSelect>
                <small>{updatingPriority ? t("Reposicionando na fila…") : t("Prioridade atual: {priority}", { priority: formatarPrioridade(execution.priority) })}</small>
              </div> : (
                <div className="execution-queue-priority-readonly">
                  <span>{t("Prioridade operacional")}</span>
                  <strong>{formatarPrioridade(execution.priority)}</strong>
                  <small>{t("Consulte a ordem atual sem alterar a fila.")}</small>
                </div>
              )}
            </section>
          )}

          <section className="execution-detail-section" aria-labelledby="execution-identifiers-title">
            <span className="execution-detail-label" id="execution-identifiers-title">{t("Identificadores operacionais")}</span>
            <dl className="execution-identifiers">
              <div><dt>{t("Dispositivo")}</dt><dd>{execution.agent_id}</dd></div>
              <div><dt>{t("Pacote")}</dt><dd>{execution.filename}</dd></div>
              {execution.folder_name && <div><dt>{t("Pasta")}</dt><dd>{execution.folder_name}</dd></div>}
              {execution.schedule_run_id && <div><dt>{t("Ocorrência")}</dt><dd>{execution.schedule_run_id}</dd></div>}
            </dl>
          </section>

          {execution.error_message && (
            <section className="execution-detail-section execution-detail-section--error">
              <span className="execution-detail-label">{t("Falha registrada")}</span>
              <div className="execution-error-box">{recordedText(execution.error_message)}</div>
            </section>
          )}
        </div>

        {actionsBlockedReason && <p className="execution-modal-blocked" role="status">{actionsBlockedReason}</p>}
        <footer className="execution-modal-actions ui-modal-footer">
          <Button variant="ghost" size="sm" onClick={() => void copyDiagnostics()}>
            <Copy size={15} aria-hidden="true" /> {t("Copiar resumo")}
          </Button>
          <div>
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("Fechar")}</Button>
            {canStop && paraLiberar !== null && (
              <Button variant="secondary" disabled={blocked} busy={releasing} loadingLabel={t("Liberando máquina")}
                onClick={() => void onReleaseMachine(paraLiberar, execution.agent_id)}>
                <Unlock size={15} aria-hidden="true" /> {t("Liberar máquina")}
              </Button>
            )}
            {canCancel && execution.status === "queued" && (
              <Button variant="danger" disabled={blocked} busy={cancelling} loadingLabel={t("Cancelando execução")}
                onClick={() => void onCancelExecution(execution.id)}>{t("Cancelar da fila")}</Button>
            )}
            {canStop && execution.status === "running" && (
              <Button variant="danger" disabled={blocked} busy={stopping} loadingLabel={t("Parando execução")}
                onClick={() => void onStopExecution(execution.id, execution.agent_id)}>
                <CircleStop size={15} aria-hidden="true" /> {t("Parar execução")}
              </Button>
            )}
          </div>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
