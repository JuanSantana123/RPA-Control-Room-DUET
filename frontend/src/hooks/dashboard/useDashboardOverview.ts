import { useRef, useState } from "react";

import api from "../../services/api";
import type { DashboardOverview, DashboardPeriod } from "../../types/dashboard";
import { getApiErrorMessage, isAccessDenied } from "../../utils/apiErrors";
import { retryDelayMs } from "../../utils/dashboardOverview";
import { usePollingTask } from "../async/usePollingTask";
import { t } from "../../i18n/index.ts";

const REFRESH_MS = 10_000;

/**
 * Uma única consulta alimenta indicadores, gráficos, agenda e alertas. Em falha,
 * os últimos dados válidos continuam na tela junto com o aviso, e as novas
 * tentativas ficam cada vez mais espaçadas.
 */
export function useDashboardOverview(period: DashboardPeriod) {
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [receivedAt, setReceivedAt] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  /** Horário do navegador da próxima tentativa automática; nulo durante uma consulta. */
  const [nextAttemptAt, setNextAttemptAt] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);
  const failures = useRef(0);

  const load = async (signal: AbortSignal) => {
    setNextAttemptAt(null);
    try {
      const { data } = await api.get<DashboardOverview>("/dashboard/overview", { params: { period }, signal });
      if (signal.aborted) return;
      failures.current = 0;
      setOverview(data);
      setReceivedAt(Date.now());
      setError("");
    } catch (failure) {
      if (signal.aborted) return;
      failures.current += 1;
      // Permissão retirada: o que estava na tela não pode continuar visível.
      if (isAccessDenied(failure)) {
        setOverview(null);
        setReceivedAt(null);
      }
      setError(getApiErrorMessage(failure, t("Não foi possível carregar a Visão geral.")));
      setNextAttemptAt(Date.now() + retryDelayMs(failures.current));
    }
    setRefreshing(false);
  };

  usePollingTask(load, {
    intervalMs: REFRESH_MS,
    nextDelayMs: () => failures.current === 0 ? REFRESH_MS : retryDelayMs(failures.current),
    restartKey: `${period}:${attempt}`,
  });

  const refresh = () => {
    setRefreshing(true);
    setAttempt((current) => current + 1);
  };

  return { overview, receivedAt, error, refreshing, nextAttemptAt, refresh };
}
