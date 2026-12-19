import { BellRing, ChevronRight, CircleAlert, CircleCheck, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/useAuth";
import type { DashboardAlert } from "../../types/dashboard";
import { alertsSummary, describeAlert, formatDateTime } from "../../utils/dashboardOverview";
import EmptyState from "../ui/EmptyState";
import PanelHeader from "../ui/PanelHeader";

export default function DashboardAlerts({ alerts }: { alerts: DashboardAlert[] }) {
  const { can } = useAuth();

  return (
    <section className="dash-panel">
      <PanelHeader icon={<BellRing size={18} aria-hidden="true" />} title="Alertas operacionais" description={alertsSummary(alerts)} />
      {alerts.length === 0 ? (
        <EmptyState compact icon={<CircleCheck size={22} aria-hidden="true" />} title="Nenhum alerta operacional no momento." description="Dispositivos, fila e agenda sem pendências." />
      ) : (
        <ul className="dash-list">
          {alerts.map((alert) => {
            const { title, detail, to, permission } = describeAlert(alert);
            const critical = alert.severity === "critical";
            const Icon = critical ? CircleAlert : TriangleAlert;
            const when = [detail, formatDateTime(alert.occurred_at)].filter((part) => part && part !== "—").join(" · ");
            const content = (
              <>
                <span className="dash-alert__icon" aria-hidden="true"><Icon size={18} strokeWidth={1.9} /></span>
                <span className="dash-list__copy">
                  <strong title={title}>{title}</strong>
                  <small title={when}>{when}</small>
                </span>
                <span className="dash-alert__level">{critical ? "Crítico" : "Atenção"}</span>
              </>
            );
            const className = `dash-list__row dash-alert dash-alert--${alert.severity}`;
            return (
              <li key={alert.kind}>
                {can(permission)
                  ? <Link to={to} className={className}>{content}<ChevronRight size={16} aria-hidden="true" /></Link>
                  : <div className={className}>{content}</div>}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
