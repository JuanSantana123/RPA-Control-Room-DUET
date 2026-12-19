import { useEffect, useState } from "react";

/**
 * Relógio do servidor em milissegundos, avançando sozinho entre as consultas.
 * Um computador com hora errada não altera durações nem tempos restantes.
 */
export function useServerNow(generatedAt: string | null, receivedAt: number | null, intervalMs: number): number {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);

  const server = generatedAt ? new Date(generatedAt).getTime() : Number.NaN;
  if (receivedAt === null || Number.isNaN(server)) return now;
  return server + Math.max(0, now - receivedAt);
}
