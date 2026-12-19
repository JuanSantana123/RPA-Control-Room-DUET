import { useEffect, useState } from "react";

import { serverTimeAt } from "../../utils/dashboardOverview";

/**
 * Relógio do servidor em milissegundos, avançando sozinho entre as consultas.
 * Um computador com hora errada não altera durações nem tempos restantes.
 * Nulo enquanto o servidor não informou o horário dele.
 */
export function useServerNow(generatedAt: string | null, receivedAt: number | null, intervalMs: number): number | null {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);

  return serverTimeAt(generatedAt, receivedAt, receivedAt === null ? now : Math.max(now, receivedAt));
}
