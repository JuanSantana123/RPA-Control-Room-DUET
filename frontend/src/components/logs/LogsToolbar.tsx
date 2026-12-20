import PremiumSelect from "../ui/PremiumSelect";
import { Switch } from "../ui/Switch";
import SearchField from "../ui/SearchField";
import { TextField } from "../ui/TextField";
import {
  LOG_PERIOD_OPTIONS,
  type LogPeriodPreset,
  type LogPeriodSelection,
} from "./logPeriod";
import { t } from "../../i18n/index.ts";

export type LogLevelFilter = "all" | "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL";
export type LogCategoryFilter =
  | "all"
  | "SYSTEM"
  | "AUDIT"
  | "SECURITY"
  | "INTEGRATION";
interface LogsToolbarProps {
  query: string;
  level: LogLevelFilter;
  category: LogCategoryFilter;
  component: string;
  components: string[];
  autoRefresh: boolean;
  period: LogPeriodSelection;
  periodError?: string;
  onPeriodChange: (value: LogPeriodSelection) => void;
  onQueryChange: (value: string) => void;
  onLevelChange: (value: LogLevelFilter) => void;
  onCategoryChange: (value: LogCategoryFilter) => void;
  onComponentChange: (value: string) => void;
  onAutoRefreshChange: (value: boolean) => void;
}

export default function LogsToolbar({
  query,
  level,
  category,
  component,
  components,
  autoRefresh,
  period,
  periodError,
  onPeriodChange,
  onQueryChange,
  onLevelChange,
  onCategoryChange,
  onComponentChange,
  onAutoRefreshChange,
}: LogsToolbarProps) {
  return (
    <section className="logs-toolbar" aria-label={t("Filtros dos registros")}>
      <SearchField
        label={t("Pesquisar registros")}
        value={query}
        onValueChange={onQueryChange}
        placeholder={t("Mensagem, evento, usuário, recurso ou referência...")}
        containerClassName="logs-toolbar__search"
      />

      <div className="logs-toolbar__filter">
        <label htmlFor="logs-period-filter">{t("Período")}</label>
        <PremiumSelect
          id="logs-period-filter"
          value={period.preset}
          onChange={(event) =>
            onPeriodChange({ ...period, preset: event.target.value as LogPeriodPreset })
          }
        >
          {LOG_PERIOD_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </PremiumSelect>
      </div>

      <div className="logs-toolbar__level">
        <label htmlFor="logs-level-filter">{t("Nível")}</label>
        <PremiumSelect
          id="logs-level-filter"
          value={level}
          onChange={(event) => onLevelChange(event.target.value as LogLevelFilter)}
        >
          <option value="all">{t("Todos os níveis")}</option>
          <option value="INFO">{t("Informação")}</option>
          <option value="WARNING">{t("Avisos")}</option>
          <option value="ERROR">{t("Erros")}</option>
          <option value="CRITICAL">{t("Críticos")}</option>
          <option value="DEBUG">{t("Depuração")}</option>
        </PremiumSelect>
      </div>

      <div className="logs-toolbar__filter">
        <label htmlFor="logs-category-filter">
          {t("Categoria")}
        </label>

        <PremiumSelect
          id="logs-category-filter"
          value={category}
          onChange={(event) =>
            onCategoryChange(
              event.target.value as LogCategoryFilter
            )
          }
        >
          <option value="all">
            {t("Todas as categorias")}
          </option>

          <option value="SYSTEM">
            {t("Sistema")}
          </option>

          <option value="AUDIT">
            {t("Auditoria")}
          </option>

          <option value="SECURITY">
            {t("Segurança")}
          </option>

          <option value="INTEGRATION">
            {t("Integrações")}
          </option>
        </PremiumSelect>
      </div>

      <div className="logs-toolbar__filter">
        <label htmlFor="logs-component-filter">
          {t("Componente")}
        </label>

        <PremiumSelect
          id="logs-component-filter"
          value={component}
          onChange={(event) =>
            onComponentChange(event.target.value)
          }
        >
          <option value="all">
            {t("Todos os componentes")}
          </option>

          {components.map((item) => (
            <option
              key={item}
              value={item}
            >
              {item}
            </option>
          ))}
        </PremiumSelect>
      </div>
      <Switch
        compact
        checked={autoRefresh}
        onChange={(event) => onAutoRefreshChange(event.target.checked)}
        label={t("Atualização automática")}
        description={autoRefresh ? t("Sincronizando a cada 5 segundos") : t("Pausada para análise")}
      />

      {period.preset === "custom" && (
        <div className="logs-toolbar__range" role="group" aria-label={t("Período personalizado")}>
          <TextField
            label="De"
            type="datetime-local"
            value={period.customStart}
            max={period.customEnd || undefined}
            onChange={(event) => onPeriodChange({ ...period, customStart: event.target.value })}
            error={periodError}
          />
          <TextField
            label={t("Até")}
            type="datetime-local"
            value={period.customEnd}
            min={period.customStart || undefined}
            onChange={(event) => onPeriodChange({ ...period, customEnd: event.target.value })}
            description={t("Horário local deste navegador.")}
          />
        </div>
      )}
    </section>
  );
}
