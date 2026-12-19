import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  explainCapacity, explainFailures, explainSuccessRate, formatClock, retryDelayMs, serverTimeAt,
  activeExecutionsLabel, alertsSummary, axisTop, axisTicks, bucketLabel, bucketTitle, dayMarks, capacity, describeAlert, failureTrend,
  formatElapsed, formatRemaining, labelStep, successRate,
} from "../src/utils/dashboardOverview.ts";
import { calcularDuracao, calcularTempoDeFila } from "../src/utils/executionFormatters.ts";
import { explicarEspera } from "../src/components/executions/queueWait.ts";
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
// Diferença em quantidade, com sinal: nunca pode ser lida como percentual.
assert.deepEqual(failureTrend(5, 2), { direction: "up", short: "+3 falhas", label: "3 a mais que no período anterior" });
assert.deepEqual(failureTrend(2, 1), { direction: "up", short: "+1 falha", label: "1 a mais que no período anterior" });
assert.deepEqual(failureTrend(1, 4), { direction: "down", short: "−3 falhas", label: "3 a menos que no período anterior" });
assert.deepEqual(failureTrend(2, 2), { direction: "same", short: "sem variação", label: "Igual ao período anterior" });

// Novas tentativas cada vez mais espaçadas, sem passar de um minuto.
assert.deepEqual([1, 2, 3, 4, 5, 50].map(retryDelayMs), [5000, 10000, 20000, 40000, 60000, 60000]);

// O horário exibido é o do servidor, mesmo com o computador adiantado.
{
  const received = 5_000_000;
  const at = serverTimeAt("2026-09-26T15:00:00", received, received + 65_000);
  assert.equal(formatClock(at), "15:01:05");
  assert.equal(serverTimeAt("2026-09-26T15:00:00", null, received), null);
  assert.equal(serverTimeAt(null, received, received), null);
  assert.equal(calcularDuracao("2026-09-26T14:58:00", null, at), calcularDuracao("2026-09-26T14:58:00", "2026-09-26T15:01:05"));
  assert.equal(calcularDuracao("2026-09-26T14:58:00", null, null), "-");
  assert.equal(calcularTempoDeFila("2026-09-26T14:49:00", at).label, "12min na fila");
}

// Explicações: cálculo, período e o que fica de fora.
{
  const day = dashboardOverview("default", "24h", ["Dashboard:view", "History:view", "Agents:view", "Executions:view", "Schedules:view"]);
  const { success, error, cancelled } = day.history.totals;
  assert.match(explainSuccessRate(day.history), new RegExp(`${success} ÷ \\(${success} \\+ ${error}\\)`));
  assert.match(explainSuccessRate(day.history), /Canceladas, paradas e sem resultado confirmado não entram/);
  assert.ok(cancelled > 0);
  assert.match(explainFailures(day.history), /Últimas 24 horas/);
  assert.match(explainFailures(day.history), /quantidade, não em percentual/);
  assert.match(explainCapacity(day.devices.states), new RegExp(`${day.devices.states.available} de `));
  assert.doesNotMatch(explainCapacity({ available: 0, busy: 0, maintenance: 0, offline: 0, stale: 0, ai_only: 2 }), /%|NaN/);
}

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

// Limites reais: a primeira e a última hora das "Últimas 24 horas" são parciais.
{
  const from = "2026-09-25T15:30:12", until = "2026-09-26T15:30:12";
  assert.equal(bucketTitle("2026-09-25T15:00:00", "hour", from, until), "25/09, 15:30 às 16:00");
  assert.equal(bucketTitle("2026-09-25T23:00:00", "hour", from, until), "25/09, 23h às 00h");
  assert.equal(bucketTitle("2026-09-26T15:00:00", "hour", from, until), "26/09, 15:00 às 15:30");
  assert.equal(bucketTitle("2026-09-25T00:00:00", "day", "2026-09-20T00:00:00", until), "25/09");
  assert.equal(bucketTitle("2026-09-26T00:00:00", "day", "2026-09-20T00:00:00", until), "26/09, até 15:30");
}
// Mudança de dia: só em gráfico por hora que passa da meia-noite.
{
  const hours = (first, count) => Array.from({ length: count }, (_, index) => ({ start: new Date(new Date(first).getTime() + index * 3_600_000) }))
    .map(({ start }) => ({ start: `${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}-${String(start.getDate()).padStart(2, "0")}T${String(start.getHours()).padStart(2, "0")}:00:00` }));
  assert.deepEqual(dayMarks(hours("2026-09-25T15:00:00", 25), "hour"), [{ index: 0, label: "25/09" }, { index: 9, label: "26/09" }]);
  // Perto demais da borda, a data do primeiro dia cederia lugar e as duas ficariam sobrepostas.
  assert.deepEqual(dayMarks(hours("2026-09-25T22:00:00", 25), "hour"), [{ index: 2, label: "26/09" }]);
  assert.deepEqual(dayMarks(hours("2026-09-26T00:00:00", 16), "hour"), []);
  assert.deepEqual(dayMarks([{ start: "2026-09-25T00:00:00" }, { start: "2026-09-26T00:00:00" }], "day"), []);
}
assert.equal(
  explicarEspera({ reason: "agent_busy", execution_id: 160, execution_active: true }, "Financeiro 03"),
  "Máquina ocupada pela execução #160. Esta execução foi enviada para Financeiro 03 e só roda nele, mesmo que outro dispositivo esteja livre.",
);
assert.equal(
  explicarEspera(null, "Financeiro 03"),
  "Aguardando a máquina ficar disponível. Esta execução foi enviada para Financeiro 03 e só roda nele, mesmo que outro dispositivo esteja livre.",
);
// Sem dispositivo conhecido, só o motivo.
assert.equal(explicarEspera(null, null), "Aguardando a máquina ficar disponível.");
assert.equal(alertsSummary([]), "Situações que pedem atenção");
assert.equal(alertsSummary([{ severity: "warning" }, { severity: "warning" }]), "2 de atenção");
assert.equal(alertsSummary([{ severity: "critical" }, { severity: "warning" }]), "1 crítico e 1 de atenção");
assert.equal(alertsSummary([{ severity: "critical" }, { severity: "critical" }]), "2 críticos");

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

// Legibilidade: contraste mínimo de 4,5 e nenhum texto menor que 12 px.
const styles = (file) => readFileSync(new URL(`../src/styles/${file}`, import.meta.url), "utf8");
const [lightTokens, darkTokens] = styles("tokens.css").split(/(?=\[data-theme="dark"\])/);
assert.ok(darkTokens, "tema escuro não encontrado em tokens.css");
const token = (theme, name) => {
  const value = theme.match(new RegExp(`--${name}:\\s*([^;]+);`))?.[1].trim();
  const alias = value?.match(/^var\(--([\w-]+)\)$/)?.[1];
  return alias ? token(theme, alias) : value;
};
const luminance = (hex) => [1, 3, 5]
  .map((at) => parseInt(hex.slice(at, at + 2), 16) / 255)
  .map((part) => (part <= 0.03928 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4))
  .reduce((sum, part, index) => sum + part * [0.2126, 0.7152, 0.0722][index], 0);
const contrast = (theme, text, back) => {
  const [high, low] = [luminance(token(theme, text)), luminance(token(theme, back))].sort((a, b) => b - a);
  return (high + 0.05) / (low + 0.05);
};
for (const [name, theme] of [["claro", lightTokens], ["escuro", darkTokens]]) {
  for (const [text, back] of [
    ["text-muted", "surface-canvas"], ["text-muted", "color-surface"], ["text-muted", "surface-raised"], ["text-muted", "surface-inset"],
    ["color-danger", "color-danger-soft"], ["color-success", "color-success-soft"], ["color-warning", "color-warning-soft"], ["color-warning", "surface-canvas"],
  ]) {
    const ratio = contrast(theme, text, back);
    assert.ok(ratio >= 4.5, `${name}: --${text} sobre --${back} tem contraste ${ratio.toFixed(2)}`);
  }
}
const sizes = [...styles("dashboard.css").matchAll(/font-size:\s*([\d.]+)(rem|px)/g)]
  .map(([, size, unit]) => Number(size) * (unit === "rem" ? 16 : 1));
assert.ok(sizes.length > 10, "tamanhos de texto não lidos");
assert.deepEqual(sizes.filter((size) => size < 12), [], "texto menor que 12 px na Visão geral");

console.log("dashboard contract: ok");
