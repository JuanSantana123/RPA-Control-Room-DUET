import { useRef, useState } from "react";

import api from "../../services/api";
import type { DashboardOverview, DashboardPeriod } from "../../types/dashboard";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { usePollingTask } from "../async/usePollingTask";

const REFRESH_MS = 10_000;

/**
 * Uma única consulta alimenta indicadores, gráficos, agenda e alertas. Em falha,
 * os últimos dados válidos continuam na tela junto com o aviso.
 */
export function useDashboardOverview(period: DashboardPeriod) {
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [receivedAt, setReceivedAt] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const sequence = useRef(0);

  const load = async (selected: DashboardPeriod, signal?: AbortSignal) => {
    const request = ++sequence.current;
    try {
      const { data } = await api.get<DashboardOverview>("/dashboard/overview", { params: { period: selected }, signal });
      if (request !== sequence.current) return;
      setOverview(data);
      setReceivedAt(Date.now());
      setError("");
    } catch (failure) {
      if (signal?.aborted || request !== sequence.current) return;
      setError(getApiErrorMessage(failure, "Não foi possível carregar a Visão geral."));
    }
  };

  usePollingTask((signal) => load(period, signal), { intervalMs: REFRESH_MS });

  const reload = async (selected: DashboardPeriod = period) => {
    setRefreshing(true);
    try {
      await load(selected);
    } finally {
      setRefreshing(false);
    }
  };

  return { overview, receivedAt, error, refreshing, reload };
}
