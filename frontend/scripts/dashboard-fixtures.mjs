/**
 * Dados controlados da Visão geral para a auditoria visual. Nada aqui vai para
 * o produto: o servidor simulado devolve isto no lugar do Control Room.
 *
 * Tudo sai de uma operação só e de um relógio só: dispositivos ocupados, fila,
 * alertas e totais são contados das mesmas execuções, como no servidor.
 */
export const DASHBOARD_NOW = "2026-09-26T15:30:00";
export const QUEUE_WARNING_SECONDS = 900;

const pad = (value) => String(value).padStart(2, "0");
const local = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
const START = new Date(DASHBOARD_NOW);
/** Fatos da operação: horários fixos, que não andam com o relógio. */
const shifted = (minutes) => local(new Date(START.getTime() + minutes * 60_000));

const JOBS = [
  ["Conciliação financeira", "Financeiro 03"], ["Importação fiscal", "Fiscal 02"], ["Cadastro de fornecedores", "Compras 01"],
  ["Folha de pagamento", "RH 03"], ["Baixa de títulos a receber da unidade Sudeste", "Financeiro 01"], ["Emissão de notas", "Fiscal 04"],
  ["Conferência de estoque", "Logística 02"], ["Envio de boletos", "Financeiro 02"], ["Leitura de contratos", "Jurídico 01"], ["Consulta de crédito", "Comercial 01"],
];
const WAITING = ["Relatório de vendas", "Emissão de notas", "Envio de boletos", "Conferência de pedidos", "Leitura de contratos", "Consulta de crédito"];
const IDLE_DEVICES = ["Recursos Humanos 03", "Compras 09", "Fiscal 09", "RH 09"];
const UPCOMING = [
  ["Importação fiscal", "Fiscal 02", 18], ["Baixa de títulos a receber da unidade Sudeste", null, 75], ["Folha de pagamento", "RH 03", 180],
  ["Envio de boletos", "Financeiro 02", 1020], ["Conferência de estoque", "Logística 02", 2880],
];

/** `others` são os dispositivos que não estão executando nada agora. */
const SCENARIOS = {
  default: { running: 2, queued: 1, queuedFor: 12, others: { available: 6, maintenance: 1, offline: 2, stale: 1 }, missed: ["Importação fiscal", -240] },
  empty: { running: 0, queued: 0, others: {}, quiet: true },
  offline: { running: 0, queued: 0, others: { offline: 12 } },
  busy: { running: 10, queued: 3, queuedFor: 31, others: { maintenance: 1, offline: 1 } },
  idle: { running: 0, queued: 0, others: { available: 9, maintenance: 1, offline: 2 } },
  many: { running: 10, queued: 6, queuedFor: 6, others: { available: 2, ai_only: 2 } },
  failures: { running: 1, queued: 1, queuedFor: 4, waitingOffline: true, others: { available: 8, maintenance: 1, offline: 2 }, failing: true, unknown: true, overdue: ["Consulta de crédito", -22] },
};
const scenarioOf = (name) => SCENARIOS[name] ?? SCENARIOS.default;

/** Resultado de uma hora inteira, contada para trás a partir de agora. */
const hourResult = (hoursAgo, { quiet, failing, unknown }) => ({
  success: quiet ? 0 : 4 + ((hoursAgo * 7) % 9),
  error: quiet ? 0 : (hoursAgo % 6 === 3 ? 2 : 0) + (failing && hoursAgo < 3 ? 5 : 0),
  cancelled: !quiet && hoursAgo % 8 === 5 ? 1 : 0,
  unknown: unknown && hoursAgo === 1 ? 1 : 0,
});
const KEYS = ["success", "error", "cancelled", "unknown"];
const add = (items) => Object.fromEntries(KEYS.map((key) => [key, items.reduce((total, item) => total + item[key], 0)]));

/** Mesmo recorte do servidor: hoje desde 00h; 24 h desde a mesma hora de ontem; dias inteiros nos demais. */
const history = (period, scenario) => {
  const hourly = period === "today" || period === "24h";
  const hours = START.getHours();
  const span = { today: hours + 1, "24h": 25, "7d": 7, "30d": 30 }[period];
  const buckets = Array.from({ length: span }, (_, index) => {
    const ago = span - 1 - index;
    if (hourly) return { start: shifted(-ago * 60).replace(/:\d\d:\d\d$/, ":00:00"), ...hourResult(ago, scenario) };
    const first = ago === 0 ? 0 : hours + 1 + (ago - 1) * 24;
    const size = ago === 0 ? hours + 1 : 24;
    return {
      start: shifted(-ago * 1440).replace(/T.*/, "T00:00:00"),
      ...add(Array.from({ length: size }, (_item, offset) => hourResult(first + offset, scenario))),
    };
  });
  const totals = add(buckets);
  return { period, unit: hourly ? "hour" : "day", start: period === "24h" ? shifted(-1440) : buckets[0].start, buckets, previous_errors: scenario.quiet ? 0 : 11, totals };
};

const alert = (kind, severity, names, occurredAt, count = names.length) => (count ? [{ kind, severity, count, names: [...new Set(names)].slice(0, 3), occurred_at: occurredAt }] : []);

function alertsOf(name, permissions) {
  const scenario = scenarioOf(name);
  const can = (permission) => permissions.includes(permission);
  const offline = scenario.others.offline ?? 0;
  const withWork = scenario.waitingOffline && can("Executions:view") ? 1 : 0;
  const names = (count) => Array.from({ length: count }, (_, index) => IDLE_DEVICES[index % IDLE_DEVICES.length]);
  const late = dashboardExecutions(name).filter((item) => item.status === "queued" && START - new Date(item.queued_at) > QUEUE_WARNING_SECONDS * 1000);
  const last24h = history("24h", scenario).totals;
  return [
    ...(can("Agents:view") ? [
      ...alert("device_offline_with_work", "critical", names(withWork), shifted(-4)),
      ...alert("device_offline", "warning", names(offline).slice(withWork), shifted(-95)),
      ...alert("device_stale", "warning", (scenario.others.stale ?? 0) ? ["Fiscal 07"] : [], shifted(-3)),
    ] : []),
    ...(can("Executions:view") ? alert("queue_delayed", "warning", late.map((item) => item.robot_name), late[0]?.queued_at ?? null) : []),
    ...(can("Schedules:view") ? [
      ...(scenario.overdue ? alert("schedule_overdue", "warning", [scenario.overdue[0]], shifted(scenario.overdue[1])) : []),
      ...(scenario.missed ? alert("schedule_missed", "warning", [scenario.missed[0]], shifted(scenario.missed[1])) : []),
    ] : []),
    ...(can("History:view") ? [
      ...alert("executions_failed", "warning", ["Importação fiscal", "Emissão de notas", "Folha de pagamento"], shifted(scenario.failing ? -6 : -180), last24h.error),
      ...alert("executions_unknown", "warning", ["Conciliação financeira"], shifted(-50), last24h.unknown),
    ] : []),
  ];
}

export function dashboardOverview(name = "default", period = "24h", permissions = [], now = START) {
  const scenario = scenarioOf(name);
  const states = { available: 0, busy: scenario.running, maintenance: 0, offline: 0, stale: 0, ai_only: 0, ...scenario.others };
  const seesAlerts = ["Agents:view", "Executions:view", "History:view", "Schedules:view"].some((item) => permissions.includes(item));
  const upcoming = scenario.quiet ? [] : UPCOMING
    .map(([robot_name, agent_name, minutes], id) => ({ id, robot_name, agent_name, next_run_at: shifted(minutes) }))
    .filter((item) => new Date(item.next_run_at) >= now);
  return {
    status: "success",
    generated_at: local(now),
    devices: { total: Object.values(states).reduce((total, value) => total + value, 0), states },
    robots_total: scenario.quiet ? 0 : 48,
    history: permissions.includes("History:view") ? history(period, scenario) : null,
    schedules: permissions.includes("Schedules:view") ? { total_active: scenario.quiet ? 0 : 14, upcoming } : null,
    alerts: seesAlerts ? alertsOf(name, permissions) : null,
  };
}

/** Execuções ativas do cenário; nulo mantém a lista padrão da auditoria. */
export function dashboardExecutions(name) {
  if (!SCENARIOS[name]) return null;
  const { running, queued, queuedFor, waitingOffline } = SCENARIOS[name];
  const base = {
    source_type: "robot", robot_version: 3, project_id: null, filename: "robo.zip", folder_name: "Operação", user_id: 1, username: "operador",
    user_name: "Operador SAVANNAZ", schedule_id: null, schedule_run_id: null, priority: "normal", finished_at: null, error_message: null,
  };
  const active = Array.from({ length: running }, (_, index) => ({
    ...base, id: 160 - index, robot_id: index + 1, robot_name: JOBS[index][0], agent_id: `runner-${index}`, agent_name: JOBS[index][1],
    pid: 4000 + index, status: "running", queued_at: shifted(-4 - index * 14), queue_position: null, queue_wait: null, started_at: shifted(-3 - index * 14),
  }));
  // Quem espera está preso ao dispositivo escolhido: o mesmo da execução que o ocupa.
  const waiting = Array.from({ length: queued }, (_, index) => {
    const holder = waitingOffline ? null : active[index % active.length];
    return {
      ...base, id: 161 + index, robot_id: 20 + index, robot_name: WAITING[index], agent_id: holder?.agent_id ?? "runner-offline", agent_name: holder?.agent_name ?? IDLE_DEVICES[0],
      pid: null, status: "queued", queued_at: shifted(-queuedFor + index), queue_position: index + 1, started_at: null,
      queue_wait: holder
        ? { reason: "agent_busy", execution_id: holder.id, execution_active: true }
        : { reason: "agent_offline", execution_id: null, execution_active: false },
    };
  });
  return [...active, ...waiting];
}
