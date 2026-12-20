// Formulário do envio de e-mail: modelos prontos e conversão de/para a API.
// Os modelos só preenchem os campos; tudo continua editável.
import type { EmailAuthMode, EmailSecretSource, EmailSecurity, EmailSettings, EmailSettingsRequest } from "../../types/emailSettings";
import { t } from "../../i18n/index.ts";

export interface EmailForm {
  host: string;
  port: string;
  security: EmailSecurity;
  fromName: string;
  fromAddress: string;
  authMode: EmailAuthMode;
  secretSource: EmailSecretSource;
  username: string;
  secret: string;
  credentialId: string;
  credentialUsernameField: string;
  credentialSecretField: string;
  usernameVariable: string;
  secretVariable: string;
  tokenUrl: string;
  clientId: string;
  scope: string;
  codeMinutes: string;
  codeAttempts: string;
  resendSeconds: string;
}

export type EmailPreset = "microsoft" | "gmail" | "other";

const MICROSOFT_HOSTS = ["smtp.office365.com", "smtp-mail.outlook.com"];
const MICROSOFT_SCOPE = "https://outlook.office365.com/.default";

export const PRESETS: Record<EmailPreset, { label: string; steps: string[] }> = {
  microsoft: {
    label: "Microsoft 365",
    get steps() { return [
      t("Na caixa que vai enviar, deixe o SMTP autenticado ligado."),
      t("No Entra ID, registre um aplicativo com a permissão de aplicativo SMTP.SendAsApp (Office 365 Exchange Online) e dê o consentimento do administrador."),
      t("No Exchange Online, cadastre o aplicativo com New-ServicePrincipal, usando o Object ID que aparece em Aplicativos empresariais."),
      t("Dê a esse aplicativo acesso à caixa com Add-MailboxPermission e FullAccess."),
      t("Preencha abaixo o endereço do token com o ID do seu diretório, o ID do aplicativo e o segredo do cliente."),
    ]; },
  },
  gmail: {
    label: "Gmail",
    get steps() { return [
      t("Ligue a verificação em duas etapas na conta que vai enviar."),
      t("Crie uma senha de app na conta Google. Ela tem 16 letras."),
      t("Use o endereço completo como usuário e a senha de app no lugar da senha normal."),
    ]; },
  },
  other: {
    get label() { return t("Outro servidor"); },
    get steps() { return [
      t("Peça ao responsável pelo e-mail o endereço do servidor, a porta e o tipo de segurança."),
      t("Se o servidor libera pelo IP desta máquina, escolha Sem login."),
    ]; },
  },
};

export function presetOf(form: EmailForm): EmailPreset {
  const host = form.host.trim().toLowerCase();
  if (MICROSOFT_HOSTS.includes(host)) return "microsoft";
  return host === "smtp.gmail.com" ? "gmail" : "other";
}

export function applyPreset(form: EmailForm, preset: EmailPreset): EmailForm {
  const clean = { ...form, secret: "" };
  if (preset === "microsoft") {
    return { ...clean, host: "smtp.office365.com", port: "587", security: "starttls", authMode: "oauth", scope: form.scope || MICROSOFT_SCOPE };
  }
  if (preset === "gmail") {
    return { ...clean, host: "smtp.gmail.com", port: "587", security: "starttls", authMode: "password" };
  }
  return { ...clean, host: "", authMode: form.authMode === "oauth" ? "password" : form.authMode };
}

export function formFrom(settings: EmailSettings): EmailForm {
  return {
    host: settings.host, port: String(settings.port), security: settings.security,
    fromName: settings.from_name, fromAddress: settings.from_address,
    authMode: settings.auth_mode, secretSource: settings.secret_source,
    username: settings.username, secret: "",
    credentialId: settings.credential_id === null ? "" : String(settings.credential_id),
    credentialUsernameField: settings.credential_username_field ?? "",
    credentialSecretField: settings.credential_secret_field ?? "",
    usernameVariable: settings.username_variable ?? "",
    secretVariable: settings.secret_variable ?? "",
    tokenUrl: settings.oauth_token_url, clientId: settings.oauth_client_id, scope: settings.oauth_scope,
    codeMinutes: String(settings.code_minutes), codeAttempts: String(settings.code_attempts),
    resendSeconds: String(settings.resend_seconds),
  };
}

/** O usuário vem do Cofre ou de uma variável, e não do campo digitado. */
export function usernameIsLinked(form: EmailForm): boolean {
  return form.secretSource === "credential" ? form.credentialUsernameField !== ""
    : form.secretSource === "variable" && form.usernameVariable !== "";
}

export function requestFrom(form: EmailForm): EmailSettingsRequest {
  const signsIn = form.authMode !== "none";
  const fromVault = signsIn && form.secretSource === "credential";
  const fromVariable = signsIn && form.secretSource === "variable";
  return {
    host: form.host.trim(), port: Number(form.port), security: form.security,
    from_name: form.fromName.trim(), from_address: form.fromAddress.trim(),
    auth_mode: form.authMode, secret_source: form.secretSource,
    username: !signsIn || usernameIsLinked(form) ? null : form.username.trim() || null,
    secret: !signsIn || fromVault || fromVariable ? null : form.secret || null,
    credential_id: fromVault && form.credentialId ? Number(form.credentialId) : null,
    credential_username_field: fromVault ? form.credentialUsernameField || null : null,
    credential_secret_field: fromVault ? form.credentialSecretField || null : null,
    username_variable: fromVariable ? form.usernameVariable || null : null,
    secret_variable: fromVariable ? form.secretVariable || null : null,
    oauth_token_url: form.tokenUrl.trim(), oauth_client_id: form.clientId.trim(), oauth_scope: form.scope.trim(),
    code_minutes: Number(form.codeMinutes), code_attempts: Number(form.codeAttempts),
    resend_seconds: Number(form.resendSeconds),
  };
}

export type EmailFormErrors = Partial<Record<keyof EmailForm, string>>;

const outside = (value: string, min: number, max: number) => {
  const number = Number(value);
  return !value.trim() || !Number.isInteger(number) || number < min || number > max
    ? t("Use um número de {min} a {max}.", { min, max }) : undefined;
};

/** Só o que dá para dizer sem o servidor, que continua validando tudo. */
export function validate(form: EmailForm, hasStoredSecret: boolean): EmailFormErrors {
  const errors: EmailFormErrors = {
    host: form.host.trim() ? undefined : t("Informe o servidor."),
    port: outside(form.port, 1, 65535),
    fromAddress: form.fromAddress.trim() ? undefined : t("Informe o e-mail do remetente."),
    codeMinutes: outside(form.codeMinutes, 1, 60),
    codeAttempts: outside(form.codeAttempts, 3, 10),
    resendSeconds: outside(form.resendSeconds, 30, 600),
  };
  if (form.authMode !== "none") {
    if (form.security === "none") errors.security = t("Com login, use STARTTLS ou SSL/TLS.");
    const fromVault = form.secretSource === "credential";
    if (fromVault && !form.credentialId) errors.credentialId = t("Escolha a credencial.");
    if (fromVault && form.credentialId && !form.credentialSecretField) errors.credentialSecretField = t("Escolha o campo.");
    if (form.secretSource === "variable" && !form.secretVariable) errors.secretVariable = t("Escolha a variável.");
    if (!usernameIsLinked(form) && !form.username.trim()) errors.username = t("Informe o usuário.");
    if (form.secretSource === "typed" && !form.secret && !hasStoredSecret) errors.secret = t("Preencha este campo.");
  }
  if (form.authMode === "oauth") {
    if (!form.tokenUrl.trim().toLowerCase().startsWith("https://")) errors.tokenUrl = t("Informe um endereço https://.");
    if (!form.clientId.trim()) errors.clientId = t("Informe o ID do aplicativo.");
    if (!form.scope.trim()) errors.scope = t("Informe o escopo.");
  }
  return Object.fromEntries(Object.entries(errors).filter(([, message]) => message));
}
