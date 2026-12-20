import { RotateCcw, SlidersHorizontal } from "lucide-react";
import PremiumSelect from "../../ui/PremiumSelect";
import { Button } from "../../ui/Button";
import { t } from "../../../i18n/index.ts";

export type DevelopmentStatusFilter = "all" | "draft" | "modified" | "published";
export type DevelopmentOriginFilter = "all" | "new" | "existing";
export type DevelopmentSort = "updated-desc" | "created-desc" | "name-asc" | "due-asc";

interface DevelopmentFiltersBarProps {
  status: DevelopmentStatusFilter;
  origin: DevelopmentOriginFilter;
  sort: DevelopmentSort;
  visibleCount: number;
  totalCount: number;
  onStatusChange: (value: DevelopmentStatusFilter) => void;
  onOriginChange: (value: DevelopmentOriginFilter) => void;
  onSortChange: (value: DevelopmentSort) => void;
  onReset: () => void;
}

export default function DevelopmentFiltersBar({ status, origin, sort, visibleCount, totalCount, onStatusChange, onOriginChange, onSortChange, onReset }: DevelopmentFiltersBarProps) {
  const hasFilters = status !== "all" || origin !== "all" || sort !== "updated-desc";

  return (
    <div className="development-filters">
      <div className="development-filters__label">
        <SlidersHorizontal size={16} strokeWidth={1.8} aria-hidden="true" />
        <span>{t("Organizar visão")}</span>
      </div>
      <PremiumSelect value={status} onChange={(event) => onStatusChange(event.target.value as DevelopmentStatusFilter)} aria-label={t("Filtrar por situação")}>
        <option value="all">{t("Todas as situações")}</option>
        <option value="draft">{t("Rascunhos")}</option>
        <option value="modified">{t("Com alterações")}</option>
        <option value="published">{t("Publicados")}</option>
      </PremiumSelect>
      <PremiumSelect value={origin} onChange={(event) => onOriginChange(event.target.value as DevelopmentOriginFilter)} aria-label={t("Filtrar por origem")}>
        <option value="all">{t("Todas as origens")}</option>
        <option value="new">{t("Novos projetos")}</option>
        <option value="existing">{t("Novas versões")}</option>
      </PremiumSelect>
      <PremiumSelect value={sort} onChange={(event) => onSortChange(event.target.value as DevelopmentSort)} aria-label={t("Ordenar projetos")}>
        <option value="updated-desc">{t("Atualizados recentemente")}</option>
        <option value="created-desc">{t("Criados recentemente")}</option>
        <option value="name-asc">{t("Nome: A–Z")}</option>
        <option value="due-asc">{t("Prazo mais próximo")}</option>
      </PremiumSelect>
      <span className="development-filters__count">{t("{visibleCount} de {totalCount}", { visibleCount, totalCount })}</span>
      <Button size="sm" disabled={!hasFilters} onClick={onReset}>
        <RotateCcw size={14} aria-hidden="true" />
        {t("Limpar")}
      </Button>
    </div>
  );
}
