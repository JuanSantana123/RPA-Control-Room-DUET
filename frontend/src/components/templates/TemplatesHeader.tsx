import { Plus } from "lucide-react";
import PageHeader from "../ui/PageHeader";
import { Button } from "../ui/Button";
import { PRODUCTS } from "../../brand/registry";
import { t } from "../../i18n/index.ts";

interface TemplatesHeaderProps {
  canCreate: boolean;
  onCreate: () => void;
}

export default function TemplatesHeader({ canCreate, onCreate }: TemplatesHeaderProps) {
  return (
    <PageHeader
      className="templates-header"
      eyebrow={PRODUCTS.elephant.name}
      title={t("Templates")}
      description={t("Gerencie projetos-base versionados para iniciar novas automações com uma estrutura pronta.")}
      actions={canCreate ? (
        <Button variant="primary" onClick={onCreate}>
          <Plus size={16} aria-hidden="true" />
          {t("Novo template")}
        </Button>
      ) : undefined}
    />
  );
}
