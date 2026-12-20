import { CalendarClock } from "lucide-react";
import { Link } from "react-router-dom";

import { useServerNow } from "../../hooks/dashboard/useServerNow";
import type { DashboardOverview } from "../../types/dashboard";
import { formatDateTime, formatRemaining } from "../../utils/dashboardOverview";
import { buttonClassName } from "../ui/buttonClasses";
import EmptyState from "../ui/EmptyState";
import PanelHeader from "../ui/PanelHeader";
import { t } from "../../i18n/index.ts";

interface DashboardUpcomingProps {
  schedules: NonNullable<DashboardOverview["schedules"]>;
  generatedAt: string;
  receivedAt: number | null;
}

export default function DashboardUpcoming({ schedules, generatedAt, receivedAt }: DashboardUpcomingProps) {
  const now = useServerNow(generatedAt, receivedAt, 15_000);

  return (
    <section className="dash-panel">
      <PanelHeader
        icon={<CalendarClock size={18} aria-hidden="true" />}
        title={t("Próximos agendamentos")}
        description={schedules.total_active === 0 ? t("Nenhum agendamento ativo") : schedules.total_active === 1 ? t("1 agendamento ativo") : t("{total_active} agendamentos ativos", { total_active: schedules.total_active })}
        actions={<Link to="/schedules" className={buttonClassName({ variant: "ghost", size: "sm" })}>{t("Ver agendamentos")}</Link>}
      />
      {schedules.upcoming.length === 0 ? (
        <EmptyState compact icon={<CalendarClock size={22} aria-hidden="true" />} title={t("Nenhum agendamento próximo")} description={t("Os horários marcados aparecem aqui.")} />
      ) : (
        <ul className="dash-list">
          {schedules.upcoming.map((schedule) => (
            <li key={schedule.id} className="dash-list__row">
              <span className="dash-list__copy">
                <strong title={schedule.robot_name}>{schedule.robot_name}</strong>
                {schedule.agent_name && <small title={schedule.agent_name}>{schedule.agent_name}</small>}
              </span>
              <span className="dash-list__when">
                <strong>{formatDateTime(schedule.next_run_at)}</strong>
                {now !== null && <small>{formatRemaining((new Date(schedule.next_run_at).getTime() - now) / 1000)}</small>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
