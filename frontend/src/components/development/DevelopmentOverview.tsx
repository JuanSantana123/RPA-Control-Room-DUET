import { CircleDotDashed, GitBranch, MessagesSquare, UsersRound } from "lucide-react";
import type { DevelopmentProject, DevelopmentStage } from "../../types/development";
import { t } from "../../i18n/index.ts";

interface DevelopmentOverviewProps {
  projects: DevelopmentProject[];
  stages: DevelopmentStage[];
}

export default function DevelopmentOverview({ projects, stages }: DevelopmentOverviewProps) {
  const inCheckout = projects.filter((project) => project.checkout).length;
  const planned = projects.filter((project) => project.due_date || project.effort_hours).length;
  const comments = projects.reduce((total, project) => total + (project.comments_count || 0), 0);

  const metrics = [
    { label: t("Projetos ativos"), value: projects.length, icon: CircleDotDashed },
    { label: t("Etapas do workflow"), value: stages.length, icon: GitBranch },
    { label: t("Em edição"), value: inCheckout, icon: UsersRound },
    { label: t("Comentários"), value: comments, icon: MessagesSquare },
  ];

  return (
    <section className="development-overview" aria-label={t("Resumo do desenvolvimento")}>
      <div className="development-overview__intro">
        <small>{t("Capacidade de entrega")}</small>
        <strong>{t("{planned} de {total} projetos possuem planejamento", { planned, total: projects.length })}</strong>
        <span>{t("Acompanhe demanda, edição, workflow e colaboração em uma única visão.")}</span>
      </div>
      <div className="development-overview__metrics">
        {metrics.map(({ label, value, icon: Icon }) => (
          <div className="development-overview__metric" key={label}>
            <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
            <strong>{value}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
