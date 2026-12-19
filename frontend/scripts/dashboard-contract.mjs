import assert from "node:assert/strict";

import {
  activeExecutionsLabel, axisTop, axisTicks, bucketLabel, capacity, describeAlert, failureTrend,
  formatElapsed, formatRemaining, labelStep, successRate,
} from "../src/utils/dashboardOverview.ts";
import { DASHBOARD_NOW, QUEUE_WARNING_SECONDS, dashboardExecutions, dashboardOverview } from "./dashboard-fixtures.mjs";

// Plural correto.
assert.equal(activeExecutionsLabel(0), "Nenhuma execução ativa");
assert.equal(activeExecutionsLabel(1), "1 execução ativa");
assert.equal(activeExecutionsLabel(2), "2 execuções ativas");

// Canceladas e desconhecidas não entram na taxa de sucesso.
assert.equal(successRate({ success: 9, error: 1, cancelled: 50, unknown: 4 }), 90);
assert.equal(successRate({ success: 0, error: 0, cancelled: 3, unknown: 0 }), null);
// Uma falha em mil não vira 100%.
assert.equal(successRate({ success: 999, error: 1, cancelled: 0, unknown: 0 }), 99);

// Capacidade conta só quem executa robôs; sem nenhum, não existe percentual.
const states = { available: 6, busy: 2, maintenance: 1, offline: 1, stale: 0, ai_only: 2 };
assert.deepEqual(capacity(states), { available: 6, total: 10, percent: 60 });
assert.equal(capacity({ ...states, available: 0, busy: 0, maintenance: 0, offline: 0 }).percent, null);

// Comparação só com o período anterior real.
assert.deepEqual(failureTrend(5, 2), { direction: "up", label: "3 a mais que no período anterior" });
assert.deepEqual(failureTrend(1, 4), { direction: "down", label: "3 a menos que no período anterior" });
assert.deepEqual(failureTrend(0, 0), { direction: "same", label: "Igual ao período anterior" });

// Eixo com números inteiros.
assert.equal(axisTop(0), 4);
assert.equal(axisTop(3), 4);
assert.equal(axisTop(4), 4);
assert.equal(axisTop(37), 40);
assert.deepEqual(axisTicks(40), [0, 10, 20, 30, 40]);
for (let value = 1; value < 5000; value += 7) {
  const top = axisTop(value);
  assert.ok(top >= value && top % 4 === 0, `eixo inválido para ${value}: ${top}`);
}
assert.equal(labelStep(24, 8), 3);
assert.equal(labelStep(7, 8), 1);
assert.equal(bucketLabel("2026-12-19T08:00:00", "hour"), "08h");
assert.equal(bucketLabel("2026-12-19T00:00:00", "day"), "19/12");

// Duração e tempo restante.
assert.equal(formatElapsed(-5), "0s");
assert.equal(formatElapsed(65), "1min 05s");
assert.equal(formatElapsed(3725), "1h 02min 05s");
assert.equal(formatElapsed(90000), "1d 1h 00min");
assert.equal(formatRemaining(-1), "Aguardando início");
assert.equal(formatRemaining(30), "em menos de 1 min");
assert.equal(formatRemaining(600), "em 10 min");
assert.equal(formatRemaining(1079), "em 18 min");
assert.equal(formatRemaining(86400 * 2 - 5), "em 2 dias");
assert.equal(formatRemaining(7500), "em 2 h 5 min");
assert.equal(formatRemaining(86400 * 3 + 5), "em 3 dias");
assert.equal(formatRemaining(86400), "em 1 dia");

// Alertas: todo tipo do servidor tem texto, destino e permissão.
for (const kind of ["device_offline_with_work", "device_offline", "device_stale", "queue_delayed", "executions_failed", "executions_unknown", "schedule_overdue", "schedule_missed"]) {
  const alert = describeAlert({ kind, severity: "warning", count: 2, names: ["A", "B"], occurred_at: null });
  assert.ok(alert.title.startsWith("2 ") && alert.to.startsWith("/") && alert.permission.includes(":"), kind);
}
assert.equal(describeAlert({ kind: "device_offline", severity: "warning", count: 1, names: ["A"], occurred_at: null }).title, "1 dispositivo desconectado");
assert.equal(describeAlert({ kind: "device_offline", severity: "warning", count: 5, names: ["A", "B", "C"], occurred_at: null }).detail, "A, B, C e mais 2");
// Cinco falhas do mesmo robô: um nome só, sem inventar "mais 4".
assert.equal(describeAlert({ kind: "executions_failed", severity: "warning", count: 5, names: ["A"], occurred_at: null }).detail, "A");

// Cenários do teste visual: um relógio e uma operação só, com as regras do servidor.
const ALL = ["Agents:view", "Executions:view", "History:view", "Schedules:view"];
const clock = new Date(DASHBOARD_NOW);
for (const name of ["default", "empty", "offline", "busy", "idle", "many", "failures"]) {
  const executions = dashboardExecutions(name);
  const day = dashboardOverview(name, "24h", ALL);
  const running = executions.filter((item) => item.status === "running");
  const alertCount = (kind) => day.alerts.find((item) => item.kind === kind)?.count ?? 0;

  assert.equal(day.devices.states.busy, new Set(running.map((item) => item.agent_id)).size, `${name}: ocupados diferentes das execuções`);
  assert.equal(running.length, new Set(running.map((item) => item.agent_id)).size, `${name}: dois robôs no mesmo dispositivo`);
  assert.equal(alertCount("executions_failed"), day.history.totals.error, `${name}: falhas em 24 h diferentes do alerta`);
  assert.equal(alertCount("device_offline") + alertCount("device_offline_with_work"), day.devices.states.offline, `${name}: desconectados sem alerta`);
  for (const item of executions) {
    assert.ok(new Date(item.queued_at) <= clock, `${name}: fila no futuro`);
    if (item.started_at) assert.ok(new Date(item.queued_at) <= new Date(item.started_at) && new Date(item.started_at) <= clock, `${name}: início incoerente`);
    if (item.queue_wait?.reason === "agent_busy") {
      const holder = running.find((other) => other.id === item.queue_wait.execution_id);
      assert.equal(holder?.agent_id, item.agent_id, `${name}: fila em dispositivo que não está ocupado`);
    }
  }
  const late = executions.filter((item) => item.status === "queued" && clock - new Date(item.queued_at) > QUEUE_WARNING_SECONDS * 1000).length;
  assert.equal(alertCount("queue_delayed"), late, `${name}: alerta de fila`);
  for (const item of day.schedules.upcoming) assert.ok(new Date(item.next_run_at) >= clock, `${name}: agendamento no passado`);

  const errors = ["today", "24h", "7d", "30d"].map((period) => dashboardOverview(name, period, ALL).history.totals.error);
  assert.ok(errors[0] <= errors[1] && errors[1] <= errors[2] && errors[2] <= errors[3], `${name}: período maior com menos falhas`);
}

console.log("dashboard contract: ok");
