import { Plus } from "lucide-react";
import PageHeader from "../ui/PageHeader";
import { Button } from "../ui/Button";

interface TemplatesHeaderProps {
  canCreate: boolean;
  onCreate: () => void;
}

export default function TemplatesHeader({ canCreate, onCreate }: TemplatesHeaderProps) {
  return (
    <PageHeader
      className="templates-header"
      eyebrow="SAVANNAZ WEAVER"
      title="Templates"
      description="Gerencie projetos-base versionados para iniciar novas automações com uma estrutura pronta."
      actions={canCreate ? (
        <Button variant="primary" onClick={onCreate}>
          <Plus size={16} aria-hidden="true" />
          Novo template
        </Button>
      ) : undefined}
    />
  );
}
