import type { ReactNode } from "react";
import { Activity, ArrowDownRight, ArrowUpRight, CircleAlert, Minus, Monitor, MonitorCheck, Workflow, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/useAuth";
import type { DashboardOverview } from "../../types/dashboard";
import { capacity, explainCapacity, explainFailures, failureTrend, periodLabel } from "../../utils/dashboardOverview";
import InfoTip from "../ui/InfoTip";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";

interface DashboardSummaryCardsProps {
  overview: DashboardOverview;
  /** Nulo: sem permissão. Indefinido: a consulta falhou, então não há número a mostrar. */
  running: number | null | undefined;
  queued: number;
  /** Último horário confirmado, quando as execuções pararam de atualizar. */
  executionsStaleSince: string | null;
}

interface IndicatorProps {
  label: string;
  value: number | undefined;
  detail: string;
  /** Texto completo quando o detalhe é resumido. */
  detailTitle?: string;
  /** O que o número conta e como é calculado. */
  help: string;
  trend?: ReactNode;
  icon: LucideIcon;
  tone: "device" | "available" | "automation" | "running" | "failure";
  to: string;
  permission: string;
}

function Indicator({ label, value, detail, detailTitle, help, trend, icon: Icon, tone, to, permission }: IndicatorProps) {
  const { can } = useAuth();
  const content = (
    <>
      <span className="dash-kpi__head">
        <span className="dash-kpi__label">{label}</span>
        <span className="dash-kpi__icon" aria-hidden="true"><Icon size={19} strokeWidth={1.9} /></span>
      </span>
      <span className="dash-kpi__figure">
        <strong className="dash-kpi__value">{value === undefined ? "—" : value.toLocaleString(intlLocale())}</strong>
        {trend}
      </span>
      <span className="dash-kpi__detail" title={value === undefined ? undefined : detailTitle ?? detail}>{value === undefined ? t("Indisponível agora") : detail}</span>
    </>
  );
  const className = `dash-kpi dash-kpi--${tone}`;
  return (
    <div className="dash-kpi-cell">
      {can(permission)
        ? <Link to={to} className={className}>{content}</Link>
        : <div className={className}>{content}</div>}
      <InfoTip subject={label} text={help} />
    </div>
  );
}

export default function DashboardSummaryCards({ overview, running, queued, executionsStaleSince }: DashboardSummaryCardsProps) {
  const { devices, history } = overview;
  const trend = history && failureTrend(history.totals.error, history.previous_errors);
  const TrendIcon = trend?.direction === "up" ? ArrowUpRight : trend?.direction === "down" ? ArrowDownRight : Minus;

  return (
    <section className="dash-kpis" aria-label={t("Indicadores da operação")}>
      <Indicator label={t("Dispositivos")} tone="device" icon={Monitor} to="/devices" permission="Agents:view"
        value={devices.total} detail={devices.total === 1 ? t("Cadastrado") : t("Cadastrados")}
        help={t("Todos os dispositivos cadastrados, em qualquer situação: disponíveis, ocupados, em manutenção, sem conexão e só para IA.")} />
      <Indicator label={t("Disponíveis")} tone="available" icon={MonitorCheck} to="/devices" permission="Agents:view"
        value={capacity(devices.states).available} detail={t("Prontos para executar")} help={explainCapacity(devices.states)} />
      <Indicator label={t("Automações")} tone="automation" icon={Workflow} to="/automations/catalog/robots" permission="Robots:view"
        value={overview.robots_total} detail={t("Publicadas no catálogo")}
        help={t("Automações publicadas no catálogo de robôs. Projetos que ainda estão em desenvolvimento não entram.")} />
      {running !== null && (
        <Indicator label={t("Em execução")} tone="running" icon={Activity} to="/executions" permission="Executions:view"
          value={running} detail={executionsStaleSince ? t("Desatualizado") : queued === 0 ? t("Nenhuma na fila") : t("{queued} na fila", { queued })}
          detailTitle={executionsStaleSince ? t("Desatualizado desde {executionsStaleSince}", { executionsStaleSince }) : undefined}
          help={t("Execuções em andamento agora. Cada execução da fila espera o dispositivo escolhido para ela: outro dispositivo livre não a recebe.")} />
      )}
      {history && trend && (
        <Indicator label={t("Falhas")} tone="failure" icon={CircleAlert} to="/history" permission="History:view"
          value={history.totals.error}
          detail={periodLabel(history.period)}
          help={explainFailures(history)}
          trend={history.totals.error + history.previous_errors > 0 && (
            <span className={`dash-kpi__trend dash-kpi__trend--${trend.direction}`} title={trend.label}>
              <TrendIcon size={13} aria-hidden="true" />
              <span aria-hidden="true">{trend.short}</span>
              <span className="sr-only">{trend.label}</span>
            </span>
          )} />
      )}
    </section>
  );
}
