import { WifiOff } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import { t } from "../../i18n/index.ts";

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
  return <>{seconds > 0 ? t("Próxima tentativa automática em {seconds} s", { seconds }) : t("Tentando conectar agora")}</>;
}

/** Nenhum dado recebido nesta sessão: a página inteira depende da conexão. */
export function DashboardUnavailable({ message, nextAttemptAt, refreshing, onRetry }: ConnectionProps) {
  return (
    <section className="dash-panel dash-unavailable" aria-label={t("Conexão interrompida")}>
      <EmptyState
        icon={<WifiOff size={26} aria-hidden="true" />}
        title={t("Não foi possível carregar a Visão geral")}
        description={message}
        action={<Button variant="primary" busy={refreshing} loadingLabel={t("Tentando novamente")} onClick={onRetry}>{t("Tentar novamente")}</Button>}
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
        title={t("Comunicação com o servidor interrompida")}
        message={t("Indicadores, gráficos, agenda e alertas estão desatualizados: são os últimos recebidos, às {updatedAt}.", { updatedAt })}
        hint={message}
        action={{ label: t("Tentar novamente"), onClick: onRetry, busy: refreshing }}
      />
      <p className="dash-live dash-live--stale">
        <span aria-hidden="true" /><strong>{t("Desatualizado")}</strong>{t("Última atualização às {updatedAt}.", { updatedAt })} <NextAttempt at={nextAttemptAt} />
      </p>
    </div>
  );
}
