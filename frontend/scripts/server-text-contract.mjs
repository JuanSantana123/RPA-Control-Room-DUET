// Mensagem do servidor em português vira inglês na tela quando o Lion está em inglês.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setLocale } from "../src/i18n/index.ts";
import serverCatalog from "../src/i18n/en/server.ts";
import { recordedText, serverText, translateServerMessages } from "../src/i18n/server.ts";

const say = "Não foi possível carregar os logs.";
assert.equal(serverText(say), say, "em português nada muda");
assert.deepEqual(translateServerMessages({ detail: say }), { detail: say });

await setLocale("en", "user");

// Igual, com partes que mudam, e nome escrito por pessoa intacto
assert.equal(serverText(say), "Could not load the logs.");
assert.equal(serverText('Robô "Conciliação de Notas" excluído com sucesso.'), 'Robot "Conciliação de Notas" deleted successfully.');
assert.equal(serverText("A variável `NOME` não existe. Crie em Variáveis antes de executar."), "The variable `NOME` does not exist. Create it in Variables before running.");
assert.equal(serverText("Informe a URL do servidor."), "Enter the server URL.");
// O padrão mais específico vence
assert.equal(serverText("Execution #1: texto que ninguém cadastrou"), "Execution #1: texto que ninguém cadastrou");
assert.equal(serverText("A biblioteca \"x\" 1.0.0 possui hash diferente do pacote importado."), serverCatalog["A biblioteca \"{0}\" {1} possui hash diferente do pacote importado."]?.replace("{0}", "x").replace("{1}", "1.0.0"));
// Começo de mensagem + lista de nomes, e complemento que também é mensagem
assert.equal(serverText("Variáveis não encontradas: A, B"), "Variables not found: A, B");
assert.equal(serverText("Máquina liberada. Agora ela está com a execução #7."), "Machine released. It now has run #7.");
// Mensagens juntadas
assert.equal(serverText(`${say} O arquivo de backup está vazio.`), "Could not load the logs. The backup file is empty.");
assert.equal(serverText(`${say} Frase que ninguém cadastrou.`), "Could not load the logs. Frase que ninguém cadastrou.");
// Chaves literais do molde
assert.equal(serverText("A variável {{xis}} não é aceita em pedido.corpo."), "The variable {{xis}} is not accepted in pedido.corpo.");
// Textos que não são mensagem
for (const text of ["", "ok", "Robô 1", "agent_busy"]) assert.equal(serverText(text), text);

// Texto guardado pode ser do robô: ou é inteiro do servidor, ou fica como foi escrito
assert.equal(recordedText(say), "Could not load the logs.");
assert.equal(recordedText('Robô "Conciliação de Notas" excluído com sucesso.'), 'Robot "Conciliação de Notas" deleted successfully.');
for (const text of [`${say} Frase do robô.`, `Traceback:\n${say}`, "Erro: planilha vazia", "Planilha não encontrada", null, ""]) assert.equal(recordedText(text), text);

// Na resposta só os campos de mensagem mudam
const reason = "O backup está vazio";
const answer = translateServerMessages({
  status: "error", message: say, warnings: [say, "x"], notices: [say], maintenance_reason: say, reason,
  robot: { name: say, message: say },
});
assert.deepEqual(answer, {
  status: "error", message: "Could not load the logs.", warnings: ["Could not load the logs.", "x"],
  notices: ["Could not load the logs."], maintenance_reason: say, reason, robot: { name: say, message: say },
});
assert.deepEqual(translateServerMessages({ detail: say }), { detail: "Could not load the logs." });
assert.deepEqual(translateServerMessages({ detail: { code: "x", message: say, name: say } }), { detail: { code: "x", message: "Could not load the logs.", name: say } });
const invalid = [{ loc: ["body"], msg: "Value error, Informe o motivo da manutenção.", type: "value_error" }];
assert.equal(translateServerMessages({ detail: invalid }).detail[0].msg, "Value error, Enter the maintenance reason.");
for (const value of [null, "texto", [{ message: say }], 3]) assert.deepEqual(translateServerMessages(value), value);
const blob = new Blob(["x"]);
assert.equal(translateServerMessages(blob), blob);

// Avisos da conversa vêm dentro de cada mensagem: quem traduz é a tela
const messageParts = readFileSync(new URL("../src/components/baboon/assistants/AssistantMessageParts.tsx", import.meta.url), "utf8");
assert.match(messageParts, /message\.notices\.map\([\s\S]{0,120}\{serverText\(notice\)\}/, "aviso da conversa sem tradução");
assert.equal(serverText("O orçamento de IA deste agente chegou ao limite."), "This agent's AI budget has reached its limit.");

// Toda mensagem do catálogo vira o próprio inglês, mesmo com padrões parecidos
const wrong = [];
for (const [key, english] of Object.entries(serverCatalog)) {
  const sample = (text) => text.replace(/\{(\d+|detalhe|numero)\}/g, (_, name) => `Zz${name}`);
  if (key !== key.trim() || /[:]$/.test(key)) continue;
  if (serverText(sample(key)) !== sample(english)) wrong.push(`${sample(key)}\n   ${serverText(sample(key))}\n   ${sample(english)}`);
}
assert.equal(wrong.length, 0, `\n${wrong.slice(0, 12).join("\n")}\n${wrong.length} errada(s)`);

const start = performance.now();
for (let i = 0; i < 300; i += 1) serverText(`Texto desconhecido número ${i} sem inglês. Outra frase.`);
assert.ok(performance.now() - start < 1500, "tradução lenta demais");
console.log(`Server text contract: ${Object.keys(serverCatalog).length} messages.`);
