import { FileArchive } from "lucide-react";
import type { ReactNode } from "react";
import type { AutomationTemplate } from "../../types/development";
import EmptyState from "../ui/EmptyState";
import PanelHeader from "../ui/PanelHeader";
import { t } from "../../i18n/index.ts";

interface TemplatesGridProps {
  templates: AutomationTemplate[];
  loading: boolean;
  children: (template: AutomationTemplate) => ReactNode;
}

export default function TemplatesGrid({ templates, loading, children }: TemplatesGridProps) {
  return (
    <section className="templates-catalog">
      <PanelHeader
        title={t("Catálogo de templates")}
        description={t("A versão atual é selecionada automaticamente ao criar uma nova automação.")}
        icon={<FileArchive size={18} />}
        actions={<span className="panel-count">{templates.length}</span>}
      />
      {loading ? (
        <EmptyState compact icon={<FileArchive />} title={t("Carregando templates")} description={t("Consultando as bases disponíveis neste ambiente.")} />
      ) : templates.length === 0 ? (
        <EmptyState icon={<FileArchive />} title={t("Nenhum template cadastrado")} description={t("Publique um pacote ZIP para disponibilizar uma base pronta aos novos projetos.")} />
      ) : (
        <div className="templates-list">{templates.map(children)}</div>
      )}
    </section>
  );
}
