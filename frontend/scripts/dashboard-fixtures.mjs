/**
 * Dados controlados da Visão geral para a auditoria visual. Nada aqui vai para
 * o produto: o servidor simulado devolve isto no lugar do Control Room.
 */
const NOW = "2026-09-26T15:00:00";

const pad = (value) => String(value).padStart(2, "0");
const local = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`;
const shifted = (minutes) => local(new Date(new Date(NOW).getTime() + minutes * 60_000));

const NAMES = [
  ["Conciliação financeira", "Financeiro 03"], ["Importação fiscal", "Fiscal 02"], ["Cadastro de fornecedores", "Compras 01"],
  ["Folha de pagamento", "RH 03"], ["Baixa de títulos a receber da unidade Sudeste", "Financeiro 01"], ["Emissão de notas", "Fiscal 04"],
  ["Conferência de estoque", "Logística 02"], ["Envio de boletos", "Financeiro 02"], ["Leitura de contratos", "Jurídico 01"], ["Consulta de crédito", "Comercial 01"],
];

const history = (period, quiet, failures) => {
  const hourly = period === "today" || period === "24h";
  const count = { today: 16, "24h": 24, "7d": 7, "30d": 30 }[period];
  const step = hourly ? 60 : 1440;
  const buckets = Array.from({ length: count }, (_, index) => {
    const scale = hourly ? 1 : 9;
    return {
      start: shifted((index - count + 1) * step).replace(/T.*/, (time) => (hourly ? time : "T00:00:00")),
      success: quiet ? 0 : (4 + ((index * 7) % 9)) * scale,
      error: quiet ? 0 : (index % 6 === 2 ? 2 : 0) + (failures && index > count - 4 ? 5 : 0),
      cancelled: quiet || index % 8 !== 5 ? 0 : 1,
      unknown: 0,
    };
  });
  const sum = (key) => buckets.reduce((total, bucket) => total + bucket[key], 0);
  return {
    period, unit: hourly ? "hour" : "day", start: buckets[0].start, buckets, previous_errors: quiet ? 0 : 11,
    totals: { success: sum("success"), error: sum("error"), cancelled: sum("cancelled"), unknown: 0 },
  };
};

const STATES = {
  default: { available: 7, busy: 1, maintenance: 1, offline: 2, stale: 1, ai_only: 0 },
  empty: { available: 0, busy: 0, maintenance: 0, offline: 0, stale: 0, ai_only: 0 },
  offline: { available: 0, busy: 0, maintenance: 0, offline: 12, stale: 0, ai_only: 0 },
  busy: { available: 0, busy: 10, maintenance: 1, offline: 1, stale: 0, ai_only: 0 },
  idle: { available: 9, busy: 0, maintenance: 1, offline: 2, stale: 0, ai_only: 0 },
  many: { available: 2, busy: 10, maintenance: 0, offline: 0, stale: 0, ai_only: 2 },
  failures: { available: 8, busy: 1, maintenance: 1, offline: 2, stale: 0, ai_only: 0 },
};

const ALERTS = {
  default: [
    { kind: "device_offline", severity: "warning", count: 2, names: ["Recursos Humanos 03", "Compras 01"], occurred_at: shifted(-95) },
    { kind: "schedule_missed", severity: "warning", count: 1, names: ["Importação fiscal"], occurred_at: shifted(-240) },
  ],
  empty: [],
  idle: [],
  offline: [{ kind: "device_offline", severity: "warning", count: 12, names: ["Financeiro 01", "Fiscal 02", "RH 03"], occurred_at: shifted(-12) }],
  busy: [{ kind: "queue_delayed", severity: "warning", count: 3, names: ["Emissão de notas", "Envio de boletos"], occurred_at: shifted(-31) }],
  many: [],
  failures: [
    { kind: "device_offline_with_work", severity: "critical", count: 1, names: ["Financeiro 03"], occurred_at: shifted(-4) },
    { kind: "executions_failed", severity: "warning", count: 19, names: ["Importação fiscal", "Emissão de notas", "Folha de pagamento"], occurred_at: shifted(-6) },
    { kind: "executions_unknown", severity: "warning", count: 1, names: ["Conciliação financeira"], occurred_at: shifted(-50) },
    { kind: "schedule_overdue", severity: "warning", count: 1, names: ["Envio de boletos"], occurred_at: shifted(-22) },
  ],
};

export function dashboardOverview(scenario = "default", period = "24h", permissions = []) {
  const states = STATES[scenario] ?? STATES.default;
  const empty = scenario === "empty";
  const upcoming = [["Importação fiscal", "Fiscal 02", 18], ["Baixa de títulos a receber da unidade Sudeste", null, 75], ["Folha de pagamento", "RH 03", 180], ["Envio de boletos", "Financeiro 02", 1020], ["Conferência de estoque", "Logística 02", 2880]];
  return {
    status: "success",
    generated_at: NOW,
    devices: { total: Object.values(states).reduce((total, value) => total + value, 0), states },
    robots_total: empty ? 0 : 48,
    history: permissions.includes("History:view") ? history(period, empty, scenario === "failures") : null,
    schedules: permissions.includes("Schedules:view")
      ? { total_active: empty ? 0 : 14, upcoming: empty ? [] : upcoming.map(([robot_name, agent_name, minutes], id) => ({ id, robot_name, agent_name, next_run_at: shifted(minutes) })) }
      : null,
    alerts: permissions.includes("Agents:view") || permissions.includes("History:view") || permissions.includes("Schedules:view") ? ALERTS[scenario] ?? ALERTS.default : null,
  };
}

/** Execuções ativas do cenário; nulo mantém a lista padrão da auditoria. */
export function dashboardExecutions(scenario) {
  const counts = { empty: [0, 0], offline: [0, 0], idle: [0, 0], busy: [10, 3], many: [10, 6], failures: [1, 0], default: [2, 1] }[scenario];
  if (!counts) return null;
  const [running, queued] = counts;
  return Array.from({ length: running + queued }, (_, index) => {
    const isRunning = index < running;
    const [robot_name, agent_name] = NAMES[index % NAMES.length];
    return {
      id: 160 - index, source_type: "robot", robot_id: index + 1, robot_version: 3, project_id: null, robot_name, filename: "robo.zip", folder_name: "Operação",
      user_id: 1, username: "operador", user_name: "Operador SAVANNAZ", agent_id: `runner-${index}`, agent_name, schedule_id: null, schedule_run_id: null,
      pid: isRunning ? 4000 + index : null, status: isRunning ? "running" : "queued", priority: "normal", queued_at: shifted(-30 - index),
      queue_position: isRunning ? null : index - running + 1, queue_wait: isRunning ? null : { reason: "agent_busy", execution_id: 160, execution_active: true },
      started_at: isRunning ? shifted(-3 - index * 14) : null, finished_at: null, error_message: null,
    };
  });
}
