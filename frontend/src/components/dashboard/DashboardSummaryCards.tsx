import type { ReactNode } from "react";
import { Activity, ArrowDownRight, ArrowUpRight, CircleAlert, Minus, Monitor, MonitorCheck, Workflow, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/useAuth";
import type { DashboardOverview } from "../../types/dashboard";
import { capacity, failureTrend, periodLabel } from "../../utils/dashboardOverview";

interface DashboardSummaryCardsProps {
  overview: DashboardOverview;
  /** Nulo: sem permissão. Indefinido: a consulta falhou, então não há número a mostrar. */
  running: number | null | undefined;
  queued: number;
}

interface IndicatorProps {
  label: string;
  value: number | undefined;
  detail: string;
  trend?: ReactNode;
  icon: LucideIcon;
  tone: "device" | "available" | "automation" | "running" | "failure";
  to: string;
  permission: string;
}

function Indicator({ label, value, detail, trend, icon: Icon, tone, to, permission }: IndicatorProps) {
  const { can } = useAuth();
  const content = (
    <>
      <span className="dash-kpi__head">
        <span className="dash-kpi__label">{label}</span>
        <span className="dash-kpi__icon" aria-hidden="true"><Icon size={19} strokeWidth={1.9} /></span>
      </span>
      <span className="dash-kpi__figure">
        <strong className="dash-kpi__value">{value === undefined ? "—" : value.toLocaleString("pt-BR")}</strong>
        {trend}
      </span>
      <span className="dash-kpi__detail">{value === undefined ? "Indisponível agora" : detail}</span>
    </>
  );
  const className = `dash-kpi dash-kpi--${tone}`;
  return can(permission)
    ? <Link to={to} className={className}>{content}</Link>
    : <div className={className}>{content}</div>;
}

export default function DashboardSummaryCards({ overview, running, queued }: DashboardSummaryCardsProps) {
  const { devices, history } = overview;
  const trend = history && failureTrend(history.totals.error, history.previous_errors);
  const TrendIcon = trend?.direction === "up" ? ArrowUpRight : trend?.direction === "down" ? ArrowDownRight : Minus;

  return (
    <section className="dash-kpis" aria-label="Indicadores da operação">
      <Indicator label="Dispositivos" tone="device" icon={Monitor} to="/devices" permission="Agents:view"
        value={devices.total} detail={devices.total === 1 ? "Cadastrado" : "Cadastrados"} />
      <Indicator label="Disponíveis" tone="available" icon={MonitorCheck} to="/devices" permission="Agents:view"
        value={capacity(devices.states).available} detail="Prontos para executar" />
      <Indicator label="Automações" tone="automation" icon={Workflow} to="/automations/catalog/robots" permission="Robots:view"
        value={overview.robots_total} detail="Robôs publicados" />
      {running !== null && (
        <Indicator label="Em execução" tone="running" icon={Activity} to="/executions" permission="Executions:view"
          value={running} detail={queued === 0 ? "Nenhuma na fila" : `${queued} na fila`} />
      )}
      {history && trend && (
        <Indicator label="Falhas" tone="failure" icon={CircleAlert} to="/history" permission="History:view"
          value={history.totals.error}
          detail={periodLabel(history.period)}
          trend={history.totals.error + history.previous_errors > 0 && (
            <span className="dash-kpi__trend" title={trend.label}>
              <TrendIcon size={13} aria-hidden="true" />
              <span aria-hidden="true">{Math.abs(history.totals.error - history.previous_errors)}</span>
              <span className="sr-only">{trend.label}</span>
            </span>
          )} />
      )}
    </section>
  );
}
