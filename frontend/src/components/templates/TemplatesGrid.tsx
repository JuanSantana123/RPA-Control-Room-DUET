import { FileArchive } from "lucide-react";
import type { ReactNode } from "react";
import type { AutomationTemplate } from "../../types/development";
import EmptyState from "../ui/EmptyState";
import PanelHeader from "../ui/PanelHeader";

interface TemplatesGridProps {
  templates: AutomationTemplate[];
  loading: boolean;
  children: (template: AutomationTemplate) => ReactNode;
}

export default function TemplatesGrid({ templates, loading, children }: TemplatesGridProps) {
  return (
    <section className="templates-catalog">
      <PanelHeader
        title="Catálogo de templates"
        description="A versão atual é selecionada automaticamente ao criar uma nova automação."
        icon={<FileArchive size={18} />}
        actions={<span className="panel-count">{templates.length}</span>}
      />
      {loading ? (
        <EmptyState compact icon={<FileArchive />} title="Carregando templates" description="Consultando as bases disponíveis neste ambiente." />
      ) : templates.length === 0 ? (
        <EmptyState icon={<FileArchive />} title="Nenhum template cadastrado" description="Publique um pacote ZIP para disponibilizar uma base pronta aos novos projetos." />
      ) : (
        <div className="templates-list">{templates.map(children)}</div>
      )}
    </section>
  );
}
