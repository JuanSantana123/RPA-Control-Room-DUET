import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import DashboardAlerts from "../components/dashboard/DashboardAlerts";
import DashboardCapacity from "../components/dashboard/DashboardCapacity";
import DashboardExecutionsChart from "../components/dashboard/DashboardExecutionsChart";
import DashboardExecutionsPanel from "../components/dashboard/DashboardExecutionsPanel";
import DashboardHeaderActions from "../components/dashboard/DashboardHeaderActions";
import DashboardSummaryCards from "../components/dashboard/DashboardSummaryCards";
import DashboardUpcoming from "../components/dashboard/DashboardUpcoming";
import ExecutionDetailsModal from "../components/executions/ExecutionDetailsModal";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { DashboardSkeleton } from "../components/ui/Skeletons";
import { useAuth } from "../context/useAuth";
import { useDashboardOverview } from "../hooks/dashboard/useDashboardOverview";
import { useExecutionsData } from "../hooks/executions/useExecutionsData";
import type { DashboardPeriod } from "../types/dashboard";
import { DEFAULT_DASHBOARD_PERIOD, parsePeriod } from "../utils/dashboardOverview";

/**
 * Visão geral: o agora (dispositivos, execuções, agenda e alertas) e os
 * resultados do período escolhido. O período nunca altera o estado atual.
 */
export default function Dashboard() {
  const { can } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const period = parsePeriod(searchParams.get("periodo"));
  const canViewExecutions = can("Executions:view");
  const { overview, receivedAt, error, refreshing, reload } = useDashboardOverview(period);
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
    void reload(next);
  };

  const refresh = () => {
    void reload();
    if (canViewExecutions) void executionsData.carregarExecucoes();
  };

  const header = (
    <PageHeader
      title="Visão geral"
      description="Acompanhe sua operação em tempo real."
      actions={<DashboardHeaderActions period={period} showPeriod={can("History:view")} refreshing={refreshing} onPeriodChange={changePeriod} onRefresh={refresh} />}
    />
  );

  if (!overview && !error) {
    return <div className="page-container dashboard-page">{header}<DashboardSkeleton /></div>;
  }

  const executionsUnknown = loadingExecutions || (Boolean(executionsError) && executions.length === 0);
  const running = executions.filter((execution) => execution.status === "running").length;
  const updatedAt = receivedAt === null ? null : new Date(receivedAt).toLocaleTimeString("pt-BR");
  const problem = error || (canViewExecutions ? executionsError : "");

  return (
    <div className="page-container dashboard-page">
      {header}

      {updatedAt && (
        <p className={`dash-live${problem ? " dash-live--stale" : ""}`}>
          <span aria-hidden="true" />{problem ? `Conexão instável. Últimos dados das ${updatedAt}` : `Atualizado às ${updatedAt}`}
        </p>
      )}

      {problem && (
        <FeedbackBanner
          tone="error"
          title={error ? "Não foi possível atualizar a Visão geral" : "Não foi possível atualizar as execuções"}
          message={problem}
          hint={overview ? "Os dados na tela são os últimos recebidos. A tela tenta de novo sozinha." : "A tela tenta de novo sozinha em alguns segundos."}
          action={{ label: "Tentar novamente", onClick: refresh, busy: refreshing }}
        />
      )}

      {overview && (
        <>
          <DashboardSummaryCards
            overview={overview}
            running={!canViewExecutions ? null : executionsUnknown ? undefined : running}
            queued={executions.length - running}
          />

          <div className={`dash-grid${overview.history ? " dash-grid--analysis" : ""}`}>
            {overview.history && <DashboardExecutionsChart history={overview.history} outdated={overview.history.period !== period} />}
            <DashboardCapacity devices={overview.devices} />
          </div>

          {canViewExecutions && (
            <DashboardExecutionsPanel
              data={executionsData}
              generatedAt={overview.generated_at}
              receivedAt={receivedAt}
              canStop={can("Executions:stop")}
              canCancel={can("Executions:cancel")}
              onViewDetails={(execution) => setSelectedId(execution.id)}
            />
          )}

          <div className={`dash-grid${overview.schedules && overview.alerts ? " dash-grid--halves" : ""}`}>
            {overview.schedules && <DashboardUpcoming schedules={overview.schedules} generatedAt={overview.generated_at} receivedAt={receivedAt} />}
            {overview.alerts && <DashboardAlerts alerts={overview.alerts} />}
          </div>
        </>
      )}

      {selected && (
        <ExecutionDetailsModal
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
