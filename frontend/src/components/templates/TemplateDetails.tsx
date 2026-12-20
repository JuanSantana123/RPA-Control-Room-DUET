import { FileArchive } from "lucide-react";
import type { ReactNode } from "react";
import type { AutomationTemplate } from "../../types/development";
import { t } from "../../i18n/index.ts";

interface TemplateDetailsProps {
  template: AutomationTemplate;
  actions: ReactNode;
  children?: ReactNode;
}

export default function TemplateDetails({ template, actions, children }: TemplateDetailsProps) {
  const currentVersion = template.versions.find((version) => version.is_current) ?? null;

  return (
    <article className={`template-card${template.is_active ? "" : " template-card--inactive"}`}>
      <div className="template-card__main">
        <div className="template-card__identity">
          <div className="template-card__icon"><FileArchive size={20} aria-hidden="true" /></div>
          <div>
            <div className="template-card__title-row">
              <h3>{template.name}</h3>
              <span className={`template-status template-status--${template.is_active ? "active" : "inactive"}`}>
                {template.is_active ? t("Ativo") : t("Inativo")}
              </span>
            </div>
            <p>{template.description || t("Sem descrição cadastrada.")}</p>
          </div>
        </div>
        <div className="template-card__version-summary">
          <span>{t("Versão atual")}</span>
          <strong>{currentVersion ? `v${currentVersion.version}` : "—"}</strong>
          <small>{template.versions.length === 1 ? t("{n} versão", { n: 1 }) : t("{n} versões", { n: template.versions.length })}</small>
        </div>
      </div>
      <div className="template-card__actions">{actions}</div>
      {children}
    </article>
  );
}
