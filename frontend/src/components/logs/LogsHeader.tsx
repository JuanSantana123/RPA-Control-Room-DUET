import { CircleAlert, Download, RefreshCw, Wifi } from "lucide-react";
import { Button } from "../ui/Button";
import PageHeader from "../ui/PageHeader";
import { intlLocale } from "../../i18n/index.ts";

interface LogsHeaderProps {
  onRefresh: () => void;
  refreshing: boolean;
  lastUpdated: Date | null;
  hasError: boolean;
  autoRefresh: boolean;
  exportCount: number;
  onExport: () => void;
}

export default function LogsHeader({ onRefresh, refreshing, lastUpdated, hasError, autoRefresh, exportCount, onExport }: LogsHeaderProps) {
  const statusLabel = hasError
    ? lastUpdated ? "Atualização interrompida" : "Control Room indisponível"
    : !autoRefresh
      ? "Atualização pausada"
    : lastUpdated
      ? `Atualizado ${lastUpdated.toLocaleTimeString(intlLocale())}`
      : "Conectando";

  return (
    <>
      <PageHeader
        eyebrow="OBSERVABILIDADE"
        title="Atividade do sistema"
        description="Investigue eventos técnicos, falhas e referências de requisição."
        actions={
          <>
            <Button
              variant="secondary"
              onClick={onExport}
              disabled={exportCount === 0}
              aria-label={`Exportar CSV (${exportCount} registros exibidos)`}
            >
              <Download size={15} aria-hidden="true" />
              Exportar CSV
            </Button>
            <Button
              variant="secondary"
              onClick={onRefresh}
              busy={refreshing}
              loadingLabel="Atualizando registros"
            >
              <RefreshCw size={15} aria-hidden="true" />
              Atualizar
            </Button>
          </>
        }
      />
      <div className="page-operational-status logs-operational-status">
        <span
          className={`logs-live-indicator${hasError ? " logs-live-indicator--error" : ""}${!autoRefresh && !hasError ? " logs-live-indicator--paused" : ""}`}
          role="status"
          aria-live="polite"
        >
          {hasError ? <CircleAlert size={14} aria-hidden="true" /> : <Wifi size={14} aria-hidden="true" />}
          {statusLabel}
        </span>
      </div>
    </>
  );
}
