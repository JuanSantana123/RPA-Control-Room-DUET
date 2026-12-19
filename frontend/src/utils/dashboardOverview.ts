import type {
  DashboardAlert, DashboardAlertKind, DashboardDeviceStates, DashboardHistory, DashboardOutcomes, DashboardPeriod,
} from "../types/dashboard";

const pad = (value: number) => String(value).padStart(2, "0");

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
  if (difference === 0) return { direction: "same" as const, short: "sem variação", label: "Igual ao período anterior" };
  const amount = Math.abs(difference);
  const unit = amount === 1 ? "falha" : "falhas";
  return difference > 0
    ? { direction: "up" as const, short: `+${amount} ${unit}`, label: `${amount} a mais que no período anterior` }
    : { direction: "down" as const, short: `−${amount} ${unit}`, label: `${amount} a menos que no período anterior` };
}

/** Espera antes da próxima tentativa, conforme as falhas seguidas. */
export function retryDelayMs(failures: number): number {
  return Math.min(60_000, 5_000 * 2 ** (Math.max(1, failures) - 1));
}

/**
 * Converte um instante do navegador para o relógio do servidor, a partir do
 * último horário que o servidor informou. Nulo enquanto não houver referência.
 */
export function serverTimeAt(generatedAt: string | null, receivedAt: number | null, browserMs: number): number | null {
  const server = generatedAt ? new Date(generatedAt).getTime() : Number.NaN;
  return receivedAt === null || Number.isNaN(server) ? null : server + (browserMs - receivedAt);
}

export function formatClock(ms: number): string {
  const date = new Date(ms);
  return [date.getHours(), date.getMinutes(), date.getSeconds()].map(pad).join(":");
}

export function explainSuccessRate({ period, totals }: DashboardHistory): string {
  const rate = successRate(totals);
  const rule = `${periodLabel(period)}. Sucessos ÷ (sucessos + falhas)`;
  const left = "Canceladas, paradas e sem resultado confirmado não entram na conta.";
  return rate === null
    ? `${rule}. Nenhuma execução terminou com sucesso ou falha. ${left}`
    : `${rule}: ${totals.success} ÷ (${totals.success} + ${totals.error}) = ${rate}%, arredondado para baixo. ${left}`;
}

export function explainFailures({ period, totals, previous_errors: previous }: DashboardHistory): string {
  return `Execuções que terminaram com falha. Período: ${periodLabel(period)}. A variação compara com o período anterior de mesma duração (${previous} antes, ${totals.error} agora) e é em quantidade, não em percentual.`;
}

export function explainCapacity(states: DashboardDeviceStates): string {
  const { available, total, percent } = capacity(states);
  const rule = "Cada dispositivo executa um robô por vez. Ocupados, em manutenção e sem conexão contam no total; os que atendem só IA ficam fora.";
  return percent === null
    ? `Nenhum dispositivo executa robôs. ${rule}`
    : `${available} de ${total} dispositivos livres agora = ${percent}%. ${rule}`;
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

export function bucketLabel(start: string, unit: "hour" | "day"): string {
  const date = new Date(start);
  return unit === "hour" ? `${pad(date.getHours())}h` : `${pad(date.getDate())}/${pad(date.getMonth() + 1)}`;
}

/** Intervalo que a coluna realmente cobre: a primeira e a última podem ser parciais. */
export function bucketTitle(start: string, unit: "hour" | "day", from: string, until: string): string {
  const date = new Date(start);
  const day = bucketLabel(start, "day");
  const clock = (value: Date) => `${pad(value.getHours())}:${pad(value.getMinutes())}`;
  const end = new Date(date);
  if (unit === "hour") end.setHours(end.getHours() + 1);
  else end.setDate(end.getDate() + 1);
  const first = new Date(Math.max(date.getTime(), new Date(from).getTime()));
  const last = new Date(Math.min(end.getTime(), new Date(until).getTime()));
  if (unit === "day") return last < end ? `${day}, até ${clock(last)}` : day;
  const whole = first.getTime() === date.getTime() && last.getTime() === end.getTime();
  return whole ? `${day}, ${pad(first.getHours())}h às ${pad(last.getHours())}h` : `${day}, ${clock(first)} às ${clock(last)}`;
}

/** Colunas mínimas entre duas datas para os textos não se sobreporem no celular. */
const DAY_LABEL_COLUMNS = 6;

/** Datas sob o eixo quando o gráfico por hora passa da meia-noite. */
export function dayMarks(buckets: { start: string }[], unit: "hour" | "day"): { index: number; label: string }[] {
  if (unit !== "hour") return [];
  const marks = buckets
    .map(({ start }, index) => ({ index, label: bucketLabel(start, "day") }))
    .filter((mark, position, all) => position === 0 || mark.label !== all[position - 1]?.label);
  const [first, second] = marks;
  if (!first || !second) return [];
  return second.index - first.index < DAY_LABEL_COLUMNS ? marks.slice(1) : marks;
}

export function alertsSummary(alerts: Pick<DashboardAlert, "severity">[]): string {
  const critical = alerts.filter(({ severity }) => severity === "critical").length;
  const warning = alerts.length - critical;
  const parts = [critical > 0 && `${critical} ${critical === 1 ? "crítico" : "críticos"}`, warning > 0 && `${warning} de atenção`].filter(Boolean);
  return parts.join(" e ") || "Situações que pedem atenção";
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
