import FeedbackBanner from "../ui/FeedbackBanner";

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
          title="Não foi possível concluir a operação"
          message={error}
          hint="Revise os dados e tente novamente."
        />
      )}
      {success && (
        <FeedbackBanner
          tone="success"
          title="Alteração concluída"
          message={success}
        />
      )}
      <section className="templates-summary" aria-label="Resumo de templates">
        <article><span>Templates</span><strong>{summary.total}</strong><small>cadastrados</small></article>
        <article><span>Ativos</span><strong>{summary.active}</strong><small>disponíveis para novos projetos</small></article>
        <article><span>Inativos</span><strong>{summary.inactive}</strong><small>preservados no histórico</small></article>
        <article><span>Versões</span><strong>{summary.totalVersions}</strong><small>snapshots imutáveis</small></article>
      </section>
    </>
  );
}
