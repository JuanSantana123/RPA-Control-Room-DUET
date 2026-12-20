import { Activity, CircleStop, Eye, TriangleAlert, Unlock, X } from "lucide-react";
import { Link } from "react-router-dom";

import { useServerNow } from "../../hooks/dashboard/useServerNow";
import type { useExecutionsData } from "../../hooks/executions/useExecutionsData";
import type { Execution } from "../../types/executions";
import { activeExecutionsLabel, formatDateTime, formatElapsed } from "../../utils/dashboardOverview";
import ExecutionStatusBadge from "../executions/ExecutionStatusBadge";
import { execucaoPresa, explicarEspera } from "../executions/queueWait";
import { Button, IconButton } from "../ui/Button";
import { buttonClassName } from "../ui/buttonClasses";
import EmptyState from "../ui/EmptyState";
import InfoTip from "../ui/InfoTip";
import PanelHeader from "../ui/PanelHeader";
import { TableSkeleton } from "../ui/Skeletons";
import { t } from "../../i18n/index.ts";

const MAX_ROWS = 6;

interface DashboardExecutionsPanelProps {
  data: ReturnType<typeof useExecutionsData>;
  generatedAt: string;
  receivedAt: number | null;
  /** Horário do servidor na última leitura das execuções, quando elas pararam de atualizar. */
  frozenAt: number | null;
  /** Por que parar, cancelar e liberar estão suspensos. Nulo: liberados. */
  blockedReason: string | null;
  onRetry: () => void;
  canStop: boolean;
  canCancel: boolean;
  onViewDetails: (execution: Execution) => void;
}

function Elapsed({ since, generatedAt, receivedAt, frozenAt }: { since: string | null; generatedAt: string; receivedAt: number | null; frozenAt: number | null }) {
  const live = useServerNow(generatedAt, receivedAt, 1000);
  const now = frozenAt ?? live;
  return <span className="dash-elapsed">{since && now !== null ? formatElapsed((now - new Date(since).getTime()) / 1000) : "—"}</span>;
}

export default function DashboardExecutionsPanel({ data, generatedAt, receivedAt, frozenAt, blockedReason, onRetry, canStop, canCancel, onViewDetails }: DashboardExecutionsPanelProps) {
  const { executions, loading, error } = data;
  const running = executions.filter((execution) => execution.status === "running");
  const waiting = executions.filter((execution) => execution.status !== "running");
  const rows = [...running, ...waiting].slice(0, MAX_ROWS);
  // Falha sem dado anterior: não se sabe quantas existem, então não se diz "nenhuma".
  const unknown = Boolean(error) && executions.length === 0;
  const summary = waiting.length > 0
    ? t("{total}: {total2} em execução e {total3} na fila", { total: activeExecutionsLabel(executions.length), total2: running.length, total3: waiting.length })
    : activeExecutionsLabel(executions.length);

  return (
    <section className="dash-panel dashboard-panel dash-executions" aria-busy={loading || undefined}>
      <PanelHeader
        icon={<Activity size={18} aria-hidden="true" />}
        title={t("Execuções em andamento")}
        description={loading ? t("Carregando execuções") : unknown ? t("Consulta indisponível") : summary}
        actions={<Link to="/executions" className={buttonClassName({ variant: "ghost", size: "sm" })}>{t("Ver todas")}</Link>}
      />
      {blockedReason && (
        <div className="dash-executions__stale" role="status">
          <TriangleAlert size={16} aria-hidden="true" /><span>{blockedReason}</span>
          <Button size="sm" busy={data.refreshing} loadingLabel={t("Tentando novamente")} onClick={onRetry}>{t("Tentar novamente")}</Button>
        </div>
      )}
      {loading ? <TableSkeleton rows={2} columns={6} /> : unknown ? (
        <EmptyState compact icon={<Activity size={22} aria-hidden="true" />} title={t("Execuções indisponíveis agora")} description={t("A tela tenta de novo sozinha. Os demais dados continuam válidos.")}
          action={<Button size="sm" busy={data.refreshing} loadingLabel={t("Tentando novamente")} onClick={onRetry}>{t("Tentar novamente")}</Button>} />
      ) : rows.length === 0 ? (
        <EmptyState compact icon={<Activity size={22} aria-hidden="true" />} title={t("Nenhuma execução ativa")} description={t("Quando um robô começar, ele aparece aqui.")} />
      ) : (
        <div className="table-container">
          <table>
            <thead><tr><th scope="col">{t("ID")}</th><th scope="col">{t("Automação")}</th><th scope="col">{t("Dispositivo")}</th><th scope="col">{t("Início")}</th><th scope="col">{t("Duração")}</th><th scope="col">{t("Situação")}</th><th scope="col" className="dash-actions-col">{t("Ações")}</th></tr></thead>
            <tbody>
              {rows.map((execution) => {
                const queued = execution.status === "queued";
                const held = execucaoPresa(execution);
                return (
                  <tr key={execution.id}>
                    <td data-label="ID" className="dash-id">#{execution.id}</td>
                    <td data-label={t("Automação")}><strong className="dash-name" title={execution.robot_name}>{execution.robot_name}</strong></td>
                    <td data-label={t("Dispositivo")}><span className="dash-name" title={execution.agent_name}>{execution.agent_name}</span></td>
                    <td data-label={t("Início")}>{queued ? t("Não iniciada") : formatDateTime(execution.started_at)}</td>
                    <td data-label={t("Duração")}>
                      <span>
                        <Elapsed since={queued ? execution.queued_at : execution.started_at} generatedAt={generatedAt} receivedAt={receivedAt} frozenAt={frozenAt} />
                        {queued && <small className="dash-waiting">{t("na fila")}</small>}
                      </span>
                    </td>
                    <td data-label={t("Situação")}>
                      <span className="dash-status">
                        <ExecutionStatusBadge status={execution.status} />
                        {queued && <InfoTip subject={t("Espera da execução {id}", { id: execution.id })} text={explicarEspera(execution.queue_wait, execution.agent_name)} />}
                      </span>
                    </td>
                    <td data-label={t("Ações")} className="dash-actions-col">
                      <div className="dash-row-actions">
                        {canStop && execution.status === "running" && (
                          <Button size="sm" variant="danger" disabled={blockedReason !== null} busy={data.parandoExecucao === execution.id} loadingLabel={t("Parando execução")} onClick={() => data.pararExecucao(execution.id, execution.agent_id)}>
                            <CircleStop size={14} aria-hidden="true" />{t("Parar")}
                          </Button>
                        )}
                        {canStop && held !== null && (
                          <Button size="sm" disabled={blockedReason !== null} busy={data.liberandoExecucao === held} loadingLabel={t("Liberando máquina")} onClick={() => data.liberarMaquina(held, execution.agent_id)}>
                            <Unlock size={14} aria-hidden="true" />{t("Liberar máquina")}
                          </Button>
                        )}
                        {canCancel && queued && (
                          <Button size="sm" variant="danger" disabled={blockedReason !== null} busy={data.cancelandoExecucao === execution.id} loadingLabel={t("Cancelando execução")} onClick={() => data.cancelarExecucao(execution.id)}>
                            <X size={14} aria-hidden="true" />{t("Cancelar")}
                          </Button>
                        )}
                        <IconButton size="sm" label={t("Ver detalhes da execução {id}", { id: execution.id })} tooltip={t("Ver detalhes")} icon={<Eye size={16} aria-hidden="true" />} onClick={() => onViewDetails(execution)} />
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {executions.length > rows.length && <p className="dash-more">{t("Mostrando {total} de {total2} execuções ativas.", { total: rows.length, total2: executions.length })}</p>}
    </section>
  );
}
