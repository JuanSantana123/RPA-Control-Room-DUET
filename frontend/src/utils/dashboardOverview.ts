import type {
  DashboardAlert, DashboardAlertKind, DashboardDeviceStates, DashboardHistory, DashboardOutcomes, DashboardPeriod,
} from "../types/dashboard";
import { intlLocale, t } from "../i18n/index.ts";

const pad = (value: number) => String(value).padStart(2, "0");

export const DASHBOARD_PERIODS: { value: DashboardPeriod; label: string }[] = [
  { value: "today", get label() { return t("Hoje"); } },
  { value: "24h", get label() { return t("Últimas 24 horas"); } },
  { value: "7d", get label() { return t("Últimos 7 dias"); } },
  { value: "30d", get label() { return t("Últimos 30 dias"); } },
];

export const DEFAULT_DASHBOARD_PERIOD: DashboardPeriod = "24h";

export function parsePeriod(value: string | null): DashboardPeriod {
  return DASHBOARD_PERIODS.find((period) => period.value === value)?.value ?? DEFAULT_DASHBOARD_PERIOD;
}

export function periodLabel(value: DashboardPeriod): string {
  return DASHBOARD_PERIODS.find((period) => period.value === value)?.label ?? "";
}

export function activeExecutionsLabel(count: number): string {
  if (count === 0) return t("Nenhuma execução ativa");
  return count === 1 ? t("1 execução ativa") : t("{count} execuções ativas", { count });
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
  if (difference === 0) return { direction: "same" as const, short: t("sem variação"), label: t("Igual ao período anterior") };
  const amount = Math.abs(difference);
  const sign = difference > 0 ? "+" : "−";
  const short = amount === 1 ? t("{sign}{amount} falha", { sign, amount }) : t("{sign}{amount} falhas", { sign, amount });
  return difference > 0
    ? { direction: "up" as const, short, label: t("{amount} a mais que no período anterior", { amount }) }
    : { direction: "down" as const, short, label: t("{amount} a menos que no período anterior", { amount }) };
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
  return date.toLocaleTimeString(intlLocale(), { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function explainSuccessRate({ period, totals }: DashboardHistory): string {
  const rate = successRate(totals);
  const rule = t("{period}. Sucessos ÷ (sucessos + falhas)", { period: periodLabel(period) });
  const left = t("Canceladas, paradas e sem resultado confirmado não entram na conta.");
  return rate === null
    ? t("{rule}. Nenhuma execução terminou com sucesso ou falha. {left}", { rule, left })
    : t("{rule}: {success} ÷ ({success} + {error}) = {rate}%, arredondado para baixo. {left}", { rule, success: totals.success, error: totals.error, rate, left });
}

export function explainFailures({ period, totals, previous_errors: previous }: DashboardHistory): string {
  return t("Execuções que terminaram com falha. Período: {period}. A variação compara com o período anterior de mesma duração ({previous} antes, {error} agora) e é em quantidade, não em percentual.", { period: periodLabel(period), previous, error: totals.error });
}

export function explainCapacity(states: DashboardDeviceStates): string {
  const { available, total, percent } = capacity(states);
  const rule = t("Cada dispositivo executa um robô por vez. Ocupados, em manutenção e sem conexão contam no total; os que atendem só IA ficam fora.");
  return percent === null
    ? t("Nenhum dispositivo executa robôs. {rule}", { rule })
    : t("{available} de {total} dispositivos livres agora = {percent}%. {rule}", { available, total, percent, rule });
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
  if (intlLocale() !== "pt-BR") return date.toLocaleString(intlLocale(), unit === "hour" ? { hour: "numeric" } : { month: "short", day: "numeric" });
  return unit === "hour" ? `${pad(date.getHours())}h` : `${pad(date.getDate())}/${pad(date.getMonth() + 1)}`;
}

const clock = (value: Date) => value.toLocaleTimeString(intlLocale(), { hour: "2-digit", minute: "2-digit" });

/** Intervalo que a coluna realmente cobre: a primeira e a última podem ser parciais. */
export function bucketTitle(start: string, unit: "hour" | "day", from: string, until: string): string {
  const date = new Date(start);
  const day = bucketLabel(start, "day");
  const end = new Date(date);
  if (unit === "hour") end.setHours(end.getHours() + 1);
  else end.setDate(end.getDate() + 1);
  const first = new Date(Math.max(date.getTime(), new Date(from).getTime()));
  const last = new Date(Math.min(end.getTime(), new Date(until).getTime()));
  if (unit === "day") return last < end ? t("{day}, até {last}", { day, last: clock(last) }) : day;
  const whole = first.getTime() === date.getTime() && last.getTime() === end.getTime();
  const show = whole ? (value: Date) => bucketLabel(value.toISOString(), "hour") : clock;
  return t("{day}, {first} às {last}", { day, first: show(first), last: show(last) });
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
  const parts = [critical > 0 && `${critical} ${critical === 1 ? t("crítico") : t("críticos")}`, warning > 0 && t("{warning} de atenção", { warning })].filter((part) => typeof part === "string");
  return new Intl.ListFormat(intlLocale()).format(parts) || t("Situações que pedem atenção");
}

export function formatDateTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return t("{day} às {hora}", { day: bucketLabel(value, "day"), hora: clock(date) });
}

export function formatElapsed(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return t("{days}d {hours}h {minutes}min", { days, hours, minutes: pad(minutes) });
  if (hours > 0) return t("{hours}h {minutes}min {pad}s", { hours, minutes: pad(minutes), pad: pad(seconds % 60) });
  return minutes > 0 ? t("{minutes}min {pad}s", { minutes, pad: pad(seconds % 60) }) : `${seconds}s`;
}

export function formatRemaining(totalSeconds: number): string {
  if (totalSeconds < 0) return t("Aguardando início");
  if (totalSeconds < 60) return t("em menos de 1 min");
  // Para cima: um horário daqui a 17min59s é lido como 18 min.
  const totalMinutes = Math.ceil(totalSeconds / 60);
  const days = Math.floor(totalMinutes / 1440);
  if (days > 0) return days === 1 ? t("em 1 dia") : t("em {days} dias", { days });
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours === 0) return t("em {minutes} min", { minutes });
  return minutes === 0 ? t("em {hours} h", { hours }) : t("em {hours} h {minutes} min", { hours, minutes });
}

const ALERTS: Record<DashboardAlertKind, { one: string; many: string; to: string; permission: string }> = {
  device_offline_with_work: { get one() { return t("dispositivo desconectado com execução pendente"); }, get many() { return t("dispositivos desconectados com execução pendente"); }, to: "/devices", permission: "Agents:view" },
  device_offline: { get one() { return t("dispositivo desconectado"); }, get many() { return t("dispositivos desconectados"); }, to: "/devices", permission: "Agents:view" },
  device_stale: { get one() { return t("dispositivo sem sinal recente"); }, get many() { return t("dispositivos sem sinal recente"); }, to: "/devices", permission: "Agents:view" },
  queue_delayed: { get one() { return t("execução esperando há muito tempo na fila"); }, get many() { return t("execuções esperando há muito tempo na fila"); }, to: "/executions", permission: "Executions:view" },
  executions_failed: { get one() { return t("execução com falha nas últimas 24 horas"); }, get many() { return t("execuções com falha nas últimas 24 horas"); }, to: "/history", permission: "History:view" },
  executions_unknown: { get one() { return t("execução sem resultado confirmado nas últimas 24 horas"); }, get many() { return t("execuções sem resultado confirmado nas últimas 24 horas"); }, to: "/history", permission: "History:view" },
  schedule_overdue: { get one() { return t("agendamento atrasado"); }, get many() { return t("agendamentos atrasados"); }, to: "/schedules", permission: "Schedules:view" },
  schedule_missed: { get one() { return t("agendamento não realizado nas últimas 24 horas"); }, get many() { return t("agendamentos não realizados nas últimas 24 horas"); }, to: "/schedules", permission: "Schedules:view" },
};

export function describeAlert(alert: DashboardAlert) {
  const copy = ALERTS[alert.kind];
  // Os nomes vêm sem repetição: só em dispositivos a sobra da contagem são outros nomes.
  const hidden = alert.kind.startsWith("device_") ? alert.count - alert.names.length : 0;
  const names = alert.names.join(", ");
  return {
    title: `${alert.count} ${alert.count === 1 ? copy.one : copy.many}`,
    detail: names && hidden > 0 ? t("{names} e mais {hidden}", { names, hidden }) : names,
    to: copy.to,
    permission: copy.permission,
  };
}
