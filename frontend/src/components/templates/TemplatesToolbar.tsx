import FeedbackBanner from "../ui/FeedbackBanner";
import { t } from "../../i18n/index.ts";

export interface TemplatesSummary {
  total: number;
  active: number;
  inactive: number;
  totalVersions: number;
}

interface TemplatesToolbarProps {
  summary: TemplatesSummary;
  error?: string;
  success?: string;
}

export default function TemplatesToolbar({ summary, error, success }: TemplatesToolbarProps) {
  return (
    <>
      {error && (
        <FeedbackBanner
          tone="error"
          title={t("Não foi possível concluir a operação")}
          message={error}
          hint={t("Revise os dados e tente novamente.")}
        />
      )}
      {success && (
        <FeedbackBanner
          tone="success"
          title={t("Alteração concluída")}
          message={success}
        />
      )}
      <section className="templates-summary" aria-label={t("Resumo de templates")}>
        <article><span>{t("Templates")}</span><strong>{summary.total}</strong><small>{t("cadastrados")}</small></article>
        <article><span>{t("Ativos")}</span><strong>{summary.active}</strong><small>{t("disponíveis para novos projetos")}</small></article>
        <article><span>{t("Inativos")}</span><strong>{summary.inactive}</strong><small>{t("preservados no histórico")}</small></article>
        <article><span>{t("Versões")}</span><strong>{summary.totalVersions}</strong><small>{t("snapshots imutáveis")}</small></article>
      </section>
    </>
  );
}
