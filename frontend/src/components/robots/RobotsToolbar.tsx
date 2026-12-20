import { Download, LayoutGrid, List, Upload } from "lucide-react";
import PremiumSelect from "../ui/PremiumSelect";
import { Button, IconButton } from "../ui/Button";
import SearchField from "../ui/SearchField";
import { t } from "../../i18n/index.ts";

export type RobotSort = "name-asc" | "name-desc" | "version-desc";
export type RobotView = "grid" | "list";

interface RobotsToolbarProps {
  query: string;
  sort: RobotSort;
  view: RobotView;
  visibleCount: number;
  totalCount: number;
  canImport: boolean;
  canExport: boolean;
  importLocation: string;
  exportDisabled?: boolean;
  onQueryChange: (value: string) => void;
  onSortChange: (value: RobotSort) => void;
  onViewChange: (value: RobotView) => void;
  onImport: () => void;
  onExport: () => void;
}

export default function RobotsToolbar({
  query,
  sort,
  view,
  visibleCount,
  totalCount,
  canImport,
  canExport,
  importLocation,
  exportDisabled = false,
  onQueryChange,
  onSortChange,
  onViewChange,
  onImport,
  onExport,
}: RobotsToolbarProps) {
  return (
    <div className="robots-toolbar">
      <SearchField
        containerClassName="robots-toolbar__search"
        label={t("Pesquisar robôs nesta localização")}
        value={query}
        placeholder={t("Pesquisar por nome, arquivo ou versão...")}
        clearLabel={t("Limpar pesquisa de robôs")}
        onValueChange={onQueryChange}
      />

      <PremiumSelect value={sort} onChange={(event) => onSortChange(event.target.value as RobotSort)} aria-label={t("Ordenar robôs")}>
        <option value="name-asc">{t("Nome: A–Z")}</option>
        <option value="name-desc">{t("Nome: Z–A")}</option>
        <option value="version-desc">{t("Versão mais recente")}</option>
      </PremiumSelect>

      <div className="robots-toolbar__view" role="group" aria-label={t("Visualização dos robôs")}>
        <IconButton size="sm" label={t("Visualização em grade")} icon={<LayoutGrid size={16} aria-hidden="true" />} aria-pressed={view === "grid"} onClick={() => onViewChange("grid")} />
        <IconButton size="sm" label={t("Visualização em lista")} icon={<List size={16} aria-hidden="true" />} aria-pressed={view === "list"} onClick={() => onViewChange("list")} />
      </div>

      <span className="robots-toolbar__count" aria-live="polite">{t("{visibleCount} de {totalCount}", { visibleCount, totalCount })}</span>

      <div className="robots-toolbar__actions">
        {canImport && (
          <Button
            variant="primary"
            title={t("Importar pacote ZIP para {importLocation}", { importLocation })}
            onClick={onImport}
          >
            <Upload size={15} strokeWidth={1.9} aria-hidden="true" />
            {t("Importar pacote")}
          </Button>
        )}

        {canExport && (
          <Button
            variant="secondary"
            title={t("Exportar um pacote publicado desta localização")}
            disabled={exportDisabled}
            onClick={onExport}
          >
            <Download size={15} strokeWidth={1.9} aria-hidden="true" />
            {t("Exportar pacote")}
          </Button>
        )}
      </div>
    </div>
  );
}
