import { t } from "../i18n/index.ts";
export type LoginFailureCode =
  | "invalid_credentials"
  | "origin_denied"
  | "rate_limited"
  | "timeout"
  | "unavailable"
  | "server_error"
  | "unknown";

export interface LoginFailure {
  code: LoginFailureCode;
  message: string;
}

const LOGIN_FAILURES: Record<LoginFailureCode, string> = {
  get invalid_credentials() { return t("Usuário ou senha não conferem. Verifique os dados e tente novamente."); },
  get origin_denied() { return t("Este endereço não está autorizado a acessar o Control Room. Abra o endereço oficial da sua instalação."); },
  get rate_limited() { return t("Muitas tentativas foram realizadas. Aguarde um minuto antes de tentar novamente."); },
  get timeout() { return t("O Control Room demorou para responder. Verifique a rede e tente novamente."); },
  get unavailable() { return t("Não foi possível alcançar o Control Room. Confirme a conexão e o endereço da instalação."); },
  get server_error() { return t("O Control Room encontrou uma falha temporária. Tente novamente ou consulte o administrador."); },
  get unknown() { return t("Não foi possível concluir o acesso. Tente novamente ou procure o administrador da instalação."); },
};

type ErrorLike = {
  code?: unknown;
  message?: unknown;
  request?: unknown;
  response?: {
    status?: unknown;
    data?: unknown;
  };
};

function errorCodeFrom(data: unknown): string {
  if (!data || typeof data !== "object") return "";
  const value = "error_code" in data ? data.error_code : "code" in data ? data.code : "";
  return typeof value === "string" ? value.toUpperCase() : "";
}

function failure(code: LoginFailureCode): LoginFailure {
  return { code, message: LOGIN_FAILURES[code] };
}

export function classifyLoginError(error: unknown): LoginFailure {
  const candidate = error && typeof error === "object" ? error as ErrorLike : {};
  const status = typeof candidate.response?.status === "number" ? candidate.response.status : 0;
  const responseCode = errorCodeFrom(candidate.response?.data);
  const transportCode = typeof candidate.code === "string" ? candidate.code.toUpperCase() : "";
  const message = typeof candidate.message === "string" ? candidate.message.toLowerCase() : "";

  if (status === 401) return failure("invalid_credentials");
  if (status === 403 && ["ORIGIN_DENIED", "ORIGIN_NOT_ALLOWED"].includes(responseCode)) {
    return failure("origin_denied");
  }
  if (status === 429) return failure("rate_limited");
  if (["ECONNABORTED", "ETIMEDOUT"].includes(transportCode) || message.includes("timeout")) {
    return failure("timeout");
  }
  if (transportCode === "ERR_NETWORK" || (candidate.request && !candidate.response)) {
    return failure("unavailable");
  }
  if (status >= 500) return failure("server_error");
  return failure("unknown");
}

export function invalidCredentialsFailure(): LoginFailure {
  return failure("invalid_credentials");
}
