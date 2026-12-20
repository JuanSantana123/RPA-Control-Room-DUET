// Contrato de idiomas: todo texto de tela passa por t(), tem inglês e a troca
// vale na hora. O português é a chave; o inglês mora em src/i18n/en.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { createServer } from "vite";
import { findTexts, parse, sourceFiles, walk } from "./i18n-scan.mjs";

/** Pastas ainda sem conversão. Vazio quando o produto inteiro estiver nos dois idiomas. */
const PENDING = [
  "src/components/agents",
  "src/components/automations",
  "src/components/baboon",
  "src/components/dashboard",
  "src/components/development",
  "src/components/executions",
  "src/components/history",
  "src/components/libraries",
  "src/components/logs",
  "src/components/robot-studio",
  "src/components/robots",
  "src/components/roles",
  "src/components/schedules",
  "src/components/templates",
  "src/components/users",
  "src/components/variables",
  "src/components/vault",
  "src/hooks/",
  "src/pages/Agents",
  "src/pages/Automations",
  "src/pages/Baboon",
  "src/pages/ComponentLab",
  "src/pages/Dashboard",
  "src/pages/Development",
  "src/pages/Executions",
  "src/pages/History",
  "src/pages/Logs",
  "src/pages/McpLoginReturn",
  "src/pages/RobotStudio",
  "src/pages/Robots",
  "src/pages/Roles",
  "src/pages/Schedules",
  "src/pages/Templates",
  "src/pages/Users",
  "src/pages/Variables",
  "src/pages/Vault",
  "src/services/",
  "src/types/",
  "src/utils/",
];
/** Textos que ficam iguais de propósito: { "arquivo": ["texto"] }. */
const { ALLOWED } = await import("./i18n-allowed.mjs");

const problems = [];
const used = new Set();

for (const file of sourceFiles("src")) {
  if (PENDING.some((prefix) => file.startsWith(prefix))) continue;
  const { source, program } = parse(file);
  const line = (position) => source.slice(0, position).split("\n").length;
  const allowed = new Set([...(ALLOWED["*"] ?? []), ...(ALLOWED[file] ?? [])]);
  for (const item of findTexts(program)) {
    if (!allowed.has("*") && !allowed.has(item.text)) problems.push(`${file}:${line(item.node.start)} texto fora de t(): ${item.text.slice(0, 80)}`);
  }
  walk(program, (node, parents) => {
    if (node.type !== "CallExpression" || node.callee.name !== "t") return;
    const key = node.arguments[0];
    if (key?.type === "Literal") {
      used.add(key.value);
      // Fora de função o texto congelaria no idioma da carga da página.
      if (!parents.some((item) => /Function/.test(item.type))) problems.push(`${file}:${line(node.start)} t() fora de função; use um getter`);
    }
  });
}

const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom", logLevel: "error", optimizeDeps: { noDiscovery: true } });
try {
  const seen = new Map();
  for (const name of readdirSync("src/i18n/en").filter((item) => item !== "index.ts")) {
    const area = (await server.ssrLoadModule(`/src/i18n/en/${name}`)).default;
    for (const [key, value] of Object.entries(area)) {
      if (seen.has(key)) problems.push(`en/${name}: chave repetida de ${seen.get(key)}: ${key}`);
      seen.set(key, name);
      const params = (text) => (text.match(/\{\w+\}/g) ?? []).sort().join();
      if (params(key) !== params(value)) problems.push(`en/${name}: parâmetros diferentes: ${key}`);
      if (!value.trim()) problems.push(`en/${name}: inglês vazio: ${key}`);
      if (/[ãõçÃÕÇ]|\b(?:não|você|para|uma|dos|das)\b/.test(value)) problems.push(`en/${name}: português no inglês: ${value}`);
      if (key.trim() === key && value.trim() !== value) problems.push(`en/${name}: espaço sobrando: ${key}`);
      if (!used.has(key) && name !== "server.ts" && PENDING.length === 0) problems.push(`en/${name}: chave sem uso: ${key}`);
    }
  }
  for (const key of used) if (!seen.has(key)) problems.push(`sem inglês: ${key}`);

  const i18n = await server.ssrLoadModule("/src/i18n/index.ts");
  assert.equal(i18n.currentLocale(), "pt-BR", "o padrão é português");
  assert.equal(i18n.t("Salvar"), "Salvar");
  assert.equal(i18n.intlLocale(), "pt-BR");
  let notified = 0;
  const stop = i18n.subscribeLocale(() => { notified += 1; });
  await i18n.setLocale("en", "user");
  assert.equal(i18n.currentLocale(), "en");
  assert.equal(i18n.t("Salvar"), "Save");
  assert.equal(i18n.intlLocale(), "en-US");
  assert.equal(notified, 1, "quem mostra texto é avisado uma vez");
  assert.equal(i18n.t("Menu de {displayName}", { displayName: "{x} $& Ana" }), "Menu for {x} $& Ana", "o valor entra literal");
  assert.equal(i18n.t("Menu de {displayName}", { displayName: null }), "Menu for ");
  // A escolha mais nova vence, mesmo que a anterior termine de carregar depois.
  await Promise.all([i18n.setLocale("en", "user"), i18n.setLocale("pt-BR", "default")]);
  assert.equal(i18n.currentLocale(), "pt-BR");
  await i18n.setLocale("xx", "user");
  assert.equal(i18n.currentLocale(), "pt-BR", "idioma desconhecido não muda nada");
  stop();
} finally {
  await server.close();
}

if (problems.length) {
  console.error(problems.slice(0, 60).join("\n"));
  console.error(`i18n contract: ${problems.length} problema(s)`);
  process.exit(1);
}
console.log(`i18n contract: ${used.size} textos com inglês`);
