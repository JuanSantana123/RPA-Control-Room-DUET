import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import DashboardAlerts from "../components/dashboard/DashboardAlerts";
import DashboardCapacity from "../components/dashboard/DashboardCapacity";
import { DashboardStale, DashboardUnavailable } from "../components/dashboard/DashboardConnection";
import DashboardExecutionDetails from "../components/dashboard/DashboardExecutionDetails";
import DashboardExecutionsChart from "../components/dashboard/DashboardExecutionsChart";
import DashboardExecutionsPanel from "../components/dashboard/DashboardExecutionsPanel";
import DashboardHeaderActions from "../components/dashboard/DashboardHeaderActions";
import DashboardSummaryCards from "../components/dashboard/DashboardSummaryCards";
import DashboardUpcoming from "../components/dashboard/DashboardUpcoming";
import PageHeader from "../components/ui/PageHeader";
import { DashboardSkeleton } from "../components/ui/Skeletons";
import { useAuth } from "../context/useAuth";
import { useDashboardOverview } from "../hooks/dashboard/useDashboardOverview";
import { useExecutionsData } from "../hooks/executions/useExecutionsData";
import type { DashboardPeriod } from "../types/dashboard";
import { DEFAULT_DASHBOARD_PERIOD, formatClock, parsePeriod, serverTimeAt } from "../utils/dashboardOverview";
import { t } from "../i18n/index.ts";

/**
 * Visão geral: o agora (dispositivos, execuções, agenda e alertas) e os
 * resultados do período escolhido. O período nunca altera o estado atual.
 */
export default function Dashboard() {
  const { can } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const period = parsePeriod(searchParams.get("periodo"));
  const canViewExecutions = can("Executions:view");
  const { overview, receivedAt, error, refreshing, nextAttemptAt, refresh: refreshOverview } = useDashboardOverview(period);
  const executionsData = useExecutionsData({ enabled: canViewExecutions });
  const { executions, loading: loadingExecutions, error: executionsError } = executionsData;
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const selected = executions.find((execution) => execution.id === selectedId) ?? null;

  const changePeriod = (next: DashboardPeriod) => {
    setSearchParams((current) => {
      const params = new URLSearchParams(current);
      if (next === DEFAULT_DASHBOARD_PERIOD) params.delete("periodo");
      else params.set("periodo", next);
      return params;
    }, { replace: true });
  };

  const refresh = () => {
    refreshOverview();
    if (canViewExecutions) void executionsData.carregarExecucoes();
  };

  const header = (
    <PageHeader
      title={t("Visão geral")}
      description={t("Acompanhe sua operação em tempo real.")}
      actions={<DashboardHeaderActions period={period} showPeriod={can("History:view")} refreshing={refreshing} onPeriodChange={changePeriod} onRefresh={refresh} />}
    />
  );

  if (!overview) {
    return (
      <div className="page-container dashboard-page">
        {header}
        {error
          ? <DashboardUnavailable message={error} nextAttemptAt={nextAttemptAt} refreshing={refreshing} onRetry={refresh} />
          : <DashboardSkeleton />}
      </div>
    );
  }

  const executionsUnknown = loadingExecutions || (Boolean(executionsError) && executions.length === 0);
  const running = executions.filter((execution) => execution.status === "running").length;
  const updatedAt = formatClock(new Date(overview.generated_at).getTime());
  // Execuções paradas no tempo: as durações param junto e as ações ficam suspensas.
  const frozenAt = executionsError && executions.length > 0
    ? serverTimeAt(overview.generated_at, receivedAt, executionsData.receivedAt ?? 0)
    : null;
  const blockedReason = frozenAt === null
    ? null
    : t("Execuções desatualizadas: última leitura às {frozenAt}. Parar, cancelar, liberar e mudar prioridade voltam quando a conexão for restabelecida.", { frozenAt: formatClock(frozenAt) });

  return (
    <div className="page-container dashboard-page">
      {header}

      {error
        ? <DashboardStale message={error} updatedAt={updatedAt} nextAttemptAt={nextAttemptAt} refreshing={refreshing} onRetry={refresh} />
        : <p className="dash-live"><span aria-hidden="true" />{t("Atualizado às {updatedAt}", { updatedAt })}</p>}

      <DashboardSummaryCards
        overview={overview}
        running={!canViewExecutions ? null : executionsUnknown ? undefined : running}
        queued={executions.length - running}
        executionsStaleSince={frozenAt === null ? null : formatClock(frozenAt)}
      />

      <div className={`dash-grid${overview.history ? " dash-grid--analysis" : ""}`}>
        {overview.history && <DashboardExecutionsChart history={overview.history} until={overview.generated_at} outdated={overview.history.period !== period} />}
        <DashboardCapacity devices={overview.devices} />
      </div>

      {canViewExecutions && (
        <DashboardExecutionsPanel
          data={executionsData}
          generatedAt={overview.generated_at}
          receivedAt={receivedAt}
          frozenAt={frozenAt}
          blockedReason={blockedReason}
          onRetry={() => void executionsData.carregarExecucoes()}
          canStop={can("Executions:stop")}
          canCancel={can("Executions:cancel")}
          onViewDetails={(execution) => setSelectedId(execution.id)}
        />
      )}

      <div className={`dash-grid${overview.schedules && overview.alerts ? " dash-grid--halves" : ""}`}>
        {overview.schedules && <DashboardUpcoming schedules={overview.schedules} generatedAt={overview.generated_at} receivedAt={receivedAt} />}
        {overview.alerts && <DashboardAlerts alerts={overview.alerts} />}
      </div>

      {selected && (
        <DashboardExecutionDetails
          generatedAt={overview.generated_at}
          receivedAt={receivedAt}
          frozenAt={frozenAt}
          actionsBlockedReason={blockedReason}
          execution={selected}
          onClose={() => setSelectedId(null)}
          stopping={executionsData.parandoExecucao === selected.id}
          cancelling={executionsData.cancelandoExecucao === selected.id}
          updatingPriority={executionsData.updatingPriority === selected.id}
          queueWarningSeconds={executionsData.queueWarningSeconds}
          canStop={can("Executions:stop")}
          canCancel={can("Executions:cancel")}
          canUpdatePriority={can("Executions:execute")}
          onStopExecution={executionsData.pararExecucao}
          releasing={executionsData.liberandoExecucao !== null}
          onReleaseMachine={executionsData.liberarMaquina}
          onCancelExecution={executionsData.cancelarExecucao}
          onUpdatePriority={executionsData.alterarPrioridade}
        />
      )}
    </div>
  );
}
