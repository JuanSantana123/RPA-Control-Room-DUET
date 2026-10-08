import assert from "node:assert/strict";
import { classifyLoginError } from "../src/utils/loginError.ts";

const cases = [
  [{ response: { status: 401, data: { detail: "invalid" } } }, "invalid_credentials"],
  [{ response: { status: 403, data: { error_code: "ORIGIN_DENIED" } } }, "origin_denied"],
  [{ response: { status: 429, data: {} } }, "rate_limited"],
  [{ code: "ECONNABORTED", message: "timeout of 15000ms exceeded" }, "timeout"],
  [{ code: "ERR_NETWORK", request: {} }, "unavailable"],
  [{ response: { status: 503, data: {} } }, "server_error"],
  [new Error("unexpected"), "unknown"],
];

for (const [error, expectedCode] of cases) {
  const failure = classifyLoginError(error);
  assert.equal(failure.code, expectedCode);
  assert.ok(failure.message.length > 24, `${expectedCode} precisa orientar a pessoa`);
}

assert.notEqual(
  classifyLoginError(cases[0][0]).message,
  classifyLoginError(cases[4][0]).message,
  "credenciais rejeitadas e indisponibilidade não podem compartilhar a mesma mensagem",
);

console.log(`login contract: ${cases.length}/${cases.length}`);
