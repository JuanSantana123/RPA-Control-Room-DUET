import { ArrowRight, Blocks, Boxes, Code2, FolderTree, PencilLine, RefreshCw, Server } from "lucide-react";
import { Link } from "react-router-dom";
import useAutomationOverview from "../../hooks/automations/useAutomationOverview";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import { Skeleton } from "../ui/Skeletons";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";

interface AutomationOverviewProps {
  canBuild: boolean;
  canCreateProject: boolean;
  canUseCatalog: boolean;
  canUseLibraries: boolean;
  canViewAgents: boolean;
}

function formatUpdatedAt(value: string | null): string {
  if (!value) return t("Sem atualização registrada");
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return t("Atualização registrada");
  return new Intl.DateTimeFormat(intlLocale(), { dateStyle: "short", timeStyle: "short" }).format(parsed);
}

export default function AutomationOverview({ canBuild, canCreateProject, canUseCatalog, canUseLibraries, canViewAgents }: AutomationOverviewProps) {
  const overview = useAutomationOverview({ canBuild, canUseCatalog, canViewAgents });
  const inCheckout = overview.projects.filter((project) => project.hasCheckout).length;

  if (overview.loading) {
    return (
      <div className="automation-overview" aria-label={t("Carregando visão geral de automações")}>
        <Skeleton className="automation-overview__welcome-skeleton" />
        <div className="automation-overview__metrics">
          {[0, 1, 2, 3].map((item) => <Skeleton key={item} className="automation-overview__metric-skeleton" />)}
        </div>
        <div className="automation-overview__columns">
          <Skeleton className="automation-overview__panel-skeleton" />
          <Skeleton className="automation-overview__panel-skeleton" />
        </div>
      </div>
    );
  }

  return (
    <div className="automation-overview">
      {overview.warnings.length > 0 && (
        <FeedbackBanner
          tone="info"
          title={t("Parte do resumo não pôde ser atualizada")}
          message={overview.warnings.join(" ")}
          hint={t("O restante do módulo continua disponível. Tente atualizar somente este resumo.")}
          action={{ label: t("Atualizar resumo"), onClick: overview.reload }}
        />
      )}

      <section className="automation-overview__welcome" aria-labelledby="automation-overview-title">
        <div>
          <span className="automation-overview__eyebrow">{t("Seu ponto de partida")}</span>
          <h2 id="automation-overview-title">{t("O que você quer fazer agora?")}</h2>
          <p>{t("Continue um trabalho em andamento ou avance diretamente para o catálogo operacional.")}</p>
        </div>
        <div className="automation-overview__welcome-actions">
          {canCreateProject && <Link className="ui-button ui-button--primary ui-button--md" to="/automations/build?action=new"><span className="ui-button__content"><PencilLine size={16} aria-hidden="true" />{t("Criar projeto")}</span></Link>}
          {canUseCatalog && <Link className="ui-button ui-button--secondary ui-button--md" to="/automations/catalog/robots"><span className="ui-button__content">{t("Abrir publicados")}<ArrowRight size={16} aria-hidden="true" /></span></Link>}
        </div>
      </section>

      <section className="automation-overview__metrics" aria-label={t("Indicadores do ciclo de automação")}>
        <article><span><Code2 size={17} aria-hidden="true" /></span><strong>{overview.projects.length}</strong><p>{t("Projetos ativos")}</p></article>
        <article><span><PencilLine size={17} aria-hidden="true" /></span><strong>{inCheckout}</strong><p>{t("Em edição")}</p></article>
        <article><span><Boxes size={17} aria-hidden="true" /></span><strong>{overview.robotCount}</strong><p>{t("Robôs na raiz")}</p></article>
        <article><span><Server size={17} aria-hidden="true" /></span><strong>{overview.availableAgentCount}</strong><p>{t("Dispositivos disponíveis")}</p></article>
      </section>

      <div className="automation-overview__columns">
        <section className="automation-overview__panel" aria-labelledby="recent-projects-title">
          <div className="automation-overview__panel-header">
            <div><span>{t("Continuidade")}</span><h3 id="recent-projects-title">{t("Projetos recentes")}</h3></div>
            {canBuild && <Link to="/automations/build">{t("Ver todos")} <ArrowRight size={14} aria-hidden="true" /></Link>}
          </div>
          {overview.projects.length > 0 ? (
            <ul className="automation-overview__project-list">
              {overview.projects.slice(0, 4).map((project) => (
                <li key={project.id}>
                  <span className="automation-overview__project-mark" aria-hidden="true" />
                  <div><strong>{project.name}</strong><small>{project.hasCheckout ? t("Em edição") : t("Disponível")} · {formatUpdatedAt(project.updatedAt)}</small></div>
                  <Link
                    to={`/development/${project.id}/studio`}
                    state={{ projectName: project.name }}
                    aria-label={t("Abrir {name} no Studio", { name: project.name })}
                  >
                    <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              icon={<Code2 />}
              title={t("Nenhum projeto em andamento")}
              description={t("Inicie uma automação do zero ou a partir de um robô já publicado.")}
              action={canCreateProject ? <Link className="ui-button ui-button--secondary ui-button--sm" to="/automations/build?action=new"><span className="ui-button__content">{t("Criar primeiro projeto")}</span></Link> : undefined}
            />
          )}
        </section>

        <section className="automation-overview__panel" aria-labelledby="catalog-access-title">
          <div className="automation-overview__panel-header">
            <div><span>{t("Operação e governança")}</span><h3 id="catalog-access-title">{t("Catálogo")}</h3></div>
            <Button variant="ghost" size="sm" busy={overview.refreshing} loadingLabel={t("Atualizando resumo")} onClick={overview.reload} aria-label={t("Atualizar resumo")}><RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}</Button>
          </div>
          <div className="automation-overview__catalog-links">
            {canUseCatalog && <Link to="/automations/catalog/robots"><span><Boxes size={18} aria-hidden="true" /></span><div><strong>{t("Robôs publicados")}</strong><small>{t("{folderCount} pastas organizacionais", { folderCount: overview.folderCount })}</small></div><ArrowRight size={16} aria-hidden="true" /></Link>}
            {canUseLibraries && <Link to="/automations/catalog/libraries"><span><Blocks size={18} aria-hidden="true" /></span><div><strong>{t("Bibliotecas")}</strong><small>{t("Versões e dependências compartilhadas")}</small></div><ArrowRight size={16} aria-hidden="true" /></Link>}
            {!canUseCatalog && !canUseLibraries && <EmptyState icon={<FolderTree />} title={t("Catálogo não disponível")} description={t("Seu perfil possui acesso somente à construção de automações.")} />}
          </div>
        </section>
      </div>
    </div>
  );
}
