import assert from "node:assert/strict";

import {
  activeExecutionsLabel, axisTop, axisTicks, bucketLabel, capacity, describeAlert, failureTrend,
  formatElapsed, formatRemaining, labelStep, successRate,
} from "../src/utils/dashboardOverview.ts";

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

console.log("dashboard contract: ok");
