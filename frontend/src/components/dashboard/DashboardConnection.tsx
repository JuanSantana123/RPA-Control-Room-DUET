import { WifiOff } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";

interface ConnectionProps {
  message: string;
  nextAttemptAt: number | null;
  refreshing: boolean;
  onRetry: () => void;
}

/** Fora de regiões anunciadas: um leitor de tela não deve ouvir cada segundo. */
function NextAttempt({ at }: { at: number | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = at === null ? 0 : Math.ceil((at - now) / 1000);
  return <>{seconds > 0 ? `Próxima tentativa automática em ${seconds} s` : "Tentando conectar agora"}</>;
}

/** Nenhum dado recebido nesta sessão: a página inteira depende da conexão. */
export function DashboardUnavailable({ message, nextAttemptAt, refreshing, onRetry }: ConnectionProps) {
  return (
    <section className="dash-panel dash-unavailable" aria-label="Conexão interrompida">
      <EmptyState
        icon={<WifiOff size={26} aria-hidden="true" />}
        title="Não foi possível carregar a Visão geral"
        description={message}
        action={<Button variant="primary" busy={refreshing} loadingLabel="Tentando novamente" onClick={onRetry}>Tentar novamente</Button>}
      />
      <p className="dash-unavailable__next"><NextAttempt at={nextAttemptAt} /></p>
    </section>
  );
}

/** Há dados anteriores: eles ficam na tela, marcados como desatualizados. */
export function DashboardStale({ message, nextAttemptAt, refreshing, onRetry, updatedAt }: ConnectionProps & { updatedAt: string }) {
  return (
    <div className="dash-stale">
      <FeedbackBanner
        tone="warning"
        title="Comunicação com o servidor interrompida"
        message={`Indicadores, gráficos, agenda e alertas estão desatualizados: são os últimos recebidos, às ${updatedAt}.`}
        hint={message}
        action={{ label: "Tentar novamente", onClick: onRetry, busy: refreshing }}
      />
      <p className="dash-live dash-live--stale">
        <span aria-hidden="true" /><strong>Desatualizado</strong>Última atualização às {updatedAt}. <NextAttempt at={nextAttemptAt} />
      </p>
    </div>
  );
}
