import { useEffect, useRef, useState } from "react";
import { resolveLogPeriod, type LogPeriodSelection } from "../../components/logs/logPeriod";
import api from "../../services/api";
import type { SystemLog } from "../../types/logs";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { usePollingTask } from "../async/usePollingTask";
import { t } from "../../i18n/index.ts";

interface LogsResponse {
  status: "success" | "error";
  logs?: SystemLog[];
  message?: string;
  total?: number;
  truncated?: boolean;
}

export interface LogsQuery {
  // Nível enviado ao servidor para que o limite valha só para ele.
  level?: string;
  period: LogPeriodSelection;
}

const RECENT_QUERY: LogsQuery = {
  period: { preset: "recent", customStart: "", customEnd: "" },
};

export function useLogsData(autoRefresh = true, query: LogsQuery = RECENT_QUERY) {
  const [logs, setLogs] = useState<SystemLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [total, setTotal] = useState(0);
  const [truncated, setTruncated] = useState(false);
  const requestSequence = useRef(0);
  const queryRef = useRef(query);
  const queryKey = JSON.stringify(query);
  // Declarado antes do efeito de recarga: a consulta nova já está na
  // referência quando o carregamento imediato a lê.
  useEffect(() => {
    queryRef.current = query;
  }, [query]);
  const appliedQueryKey = useRef(queryKey);
  // Consulta que já carregou ao menos uma vez: as próximas leituras dela
  // são atualizações em segundo plano, mesmo quando o resultado é vazio.
  const loadedQueryKey = useRef<string | null>(null);

  const carregarLogsComSinal = async (background = false, signal?: AbortSignal) => {
    const requestId = ++requestSequence.current;
    if (background) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    try {
      const currentQuery = queryRef.current;
      const currentKey = JSON.stringify(currentQuery);
      const period = resolveLogPeriod(currentQuery.period);
      if (period.error) {
        if (requestId !== requestSequence.current) return;
        // Período incompleto: nada é consultado e nenhuma linha
        // de outro período continua exibida como se fosse deste.
        setLogs([]);
        setTotal(0);
        setTruncated(false);
        setError("");
        loadedQueryKey.current = currentKey;
        return;
      }
      const response = await api.get<LogsResponse>("/logs", {
        params: {
          limit: 500,
          ...(currentQuery.level ? { level: currentQuery.level } : {}),
          ...(period.start ? { start: period.start } : {}),
          ...(period.end ? { end: period.end } : {}),
        },
        signal,
      });
      if (response.data.status !== "success") throw new Error(response.data.message || t("Falha ao consultar os logs."));
      if (requestId !== requestSequence.current) return;
      setLogs(response.data.logs ?? []);
      setTotal(response.data.total ?? response.data.logs?.length ?? 0);
      setTruncated(Boolean(response.data.truncated));
      setLastUpdated(new Date());
      setError("");
      loadedQueryKey.current = currentKey;
    } catch (requestError) {
      if (signal?.aborted || requestId !== requestSequence.current) return;
      setError(getApiErrorMessage(requestError, t("Não foi possível atualizar os logs do sistema.")));
    } finally {
      if (!signal?.aborted && requestId === requestSequence.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  };

  // Mudança de período ou nível recarrega na hora, sem esperar o próximo
  // ciclo, e descarta as linhas da consulta anterior.
  useEffect(() => {
    if (appliedQueryKey.current === queryKey) return;
    appliedQueryKey.current = queryKey;
    const controller = new AbortController();
    setLogs([]);
    setTotal(0);
    setTruncated(false);
    void carregarLogsComSinal(false, controller.signal);
    return () => controller.abort();
    // carregarLogsComSinal lê a consulta atual por referência.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queryKey]);

  usePollingTask(
    (signal) => carregarLogsComSinal(loadedQueryKey.current === JSON.stringify(queryRef.current), signal),
    { enabled: autoRefresh, intervalMs: 5000 },
  );

  return {
    logs,
    loading,
    refreshing,
    error,
    lastUpdated,
    total,
    truncated,
    carregarLogs: () => carregarLogsComSinal(true),
  };
}
