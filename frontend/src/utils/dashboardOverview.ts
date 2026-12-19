import type {
  DashboardAlert, DashboardAlertKind, DashboardDeviceStates, DashboardOutcomes, DashboardPeriod,
} from "../types/dashboard";

export const DASHBOARD_PERIODS: { value: DashboardPeriod; label: string }[] = [
  { value: "today", label: "Hoje" },
  { value: "24h", label: "Últimas 24 horas" },
  { value: "7d", label: "Últimos 7 dias" },
  { value: "30d", label: "Últimos 30 dias" },
];

export const DEFAULT_DASHBOARD_PERIOD: DashboardPeriod = "24h";

export function parsePeriod(value: string | null): DashboardPeriod {
  return DASHBOARD_PERIODS.find((period) => period.value === value)?.value ?? DEFAULT_DASHBOARD_PERIOD;
}

export function periodLabel(value: DashboardPeriod): string {
  return DASHBOARD_PERIODS.find((period) => period.value === value)?.label ?? "";
}

export function activeExecutionsLabel(count: number): string {
  if (count === 0) return "Nenhuma execução ativa";
  return count === 1 ? "1 execução ativa" : `${count} execuções ativas`;
}

/** Sucessos ÷ (sucessos + falhas). Arredonda para baixo: só há 100% sem nenhuma falha. */
export function successRate({ success, error }: DashboardOutcomes): number | null {
  const finished = success + error;
  return finished === 0 ? null : Math.floor((success / finished) * 100);
}

/** Cada dispositivo executa um robô por vez; os que só atendem IA ficam fora da conta. */
export function capacity(states: DashboardDeviceStates) {
  const total = states.available + states.busy + states.maintenance + states.offline + states.stale;
  return {
    available: states.available,
    total,
    percent: total === 0 ? null : Math.round((states.available / total) * 100),
  };
}

export function failureTrend(current: number, previous: number) {
  const difference = current - previous;
  if (difference === 0) return { direction: "same" as const, label: "Igual ao período anterior" };
  return difference > 0
    ? { direction: "up" as const, label: `${difference} a mais que no período anterior` }
    : { direction: "down" as const, label: `${-difference} a menos que no período anterior` };
}

/** Topo do eixo: múltiplo de 4, para as quatro divisões serem números inteiros. */
export function axisTop(max: number): number {
  if (max <= 4) return 4;
  const rough = max / 4;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 3, 5, 10].map((factor) => factor * magnitude).find((candidate) => candidate >= rough) ?? rough;
  return Math.ceil(step) * 4;
}

export function axisTicks(top: number): number[] {
  return [0, 1, 2, 3, 4].map((index) => (top / 4) * index);
}

/** De quantas em quantas colunas o rótulo aparece, para nunca se sobreporem. */
export function labelStep(count: number, maxLabels: number): number {
  return Math.max(1, Math.ceil(count / maxLabels));
}

const pad = (value: number) => String(value).padStart(2, "0");

export function bucketLabel(start: string, unit: "hour" | "day"): string {
  const date = new Date(start);
  return unit === "hour" ? `${pad(date.getHours())}h` : `${pad(date.getDate())}/${pad(date.getMonth() + 1)}`;
}

export function bucketTitle(start: string, unit: "hour" | "day"): string {
  const date = new Date(start);
  const day = `${pad(date.getDate())}/${pad(date.getMonth() + 1)}`;
  return unit === "hour" ? `${day}, ${pad(date.getHours())}h às ${pad((date.getHours() + 1) % 24)}h` : day;
}

export function formatDateTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)} às ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function formatElapsed(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${pad(minutes)}min`;
  if (hours > 0) return `${hours}h ${pad(minutes)}min ${pad(seconds % 60)}s`;
  return minutes > 0 ? `${minutes}min ${pad(seconds % 60)}s` : `${seconds}s`;
}

export function formatRemaining(totalSeconds: number): string {
  if (totalSeconds < 0) return "Aguardando início";
  if (totalSeconds < 60) return "em menos de 1 min";
  // Para cima: um horário daqui a 17min59s é lido como 18 min.
  const totalMinutes = Math.ceil(totalSeconds / 60);
  const days = Math.floor(totalMinutes / 1440);
  if (days > 0) return days === 1 ? "em 1 dia" : `em ${days} dias`;
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours === 0) return `em ${minutes} min`;
  return minutes === 0 ? `em ${hours} h` : `em ${hours} h ${minutes} min`;
}

const ALERTS: Record<DashboardAlertKind, { one: string; many: string; to: string; permission: string }> = {
  device_offline_with_work: { one: "dispositivo desconectado com execução pendente", many: "dispositivos desconectados com execução pendente", to: "/devices", permission: "Agents:view" },
  device_offline: { one: "dispositivo desconectado", many: "dispositivos desconectados", to: "/devices", permission: "Agents:view" },
  device_stale: { one: "dispositivo sem sinal recente", many: "dispositivos sem sinal recente", to: "/devices", permission: "Agents:view" },
  queue_delayed: { one: "execução esperando há muito tempo na fila", many: "execuções esperando há muito tempo na fila", to: "/executions", permission: "Executions:view" },
  executions_failed: { one: "execução com falha nas últimas 24 horas", many: "execuções com falha nas últimas 24 horas", to: "/history", permission: "History:view" },
  executions_unknown: { one: "execução sem resultado confirmado nas últimas 24 horas", many: "execuções sem resultado confirmado nas últimas 24 horas", to: "/history", permission: "History:view" },
  schedule_overdue: { one: "agendamento atrasado", many: "agendamentos atrasados", to: "/schedules", permission: "Schedules:view" },
  schedule_missed: { one: "agendamento não realizado nas últimas 24 horas", many: "agendamentos não realizados nas últimas 24 horas", to: "/schedules", permission: "Schedules:view" },
};

export function describeAlert(alert: DashboardAlert) {
  const copy = ALERTS[alert.kind];
  // Os nomes vêm sem repetição: só em dispositivos a sobra da contagem são outros nomes.
  const hidden = alert.kind.startsWith("device_") ? alert.count - alert.names.length : 0;
  const names = alert.names.join(", ");
  return {
    title: `${alert.count} ${alert.count === 1 ? copy.one : copy.many}`,
    detail: names && hidden > 0 ? `${names} e mais ${hidden}` : names,
    to: copy.to,
    permission: copy.permission,
  };
}
