// Formulário do envio de e-mail: modelos prontos e conversão de/para a API.
// Os modelos só preenchem os campos; tudo continua editável.
import type { EmailAuthMode, EmailSecretSource, EmailSecurity, EmailSettings, EmailSettingsRequest } from "../../types/emailSettings";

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
    steps: [
      "Na caixa que vai enviar, deixe o SMTP autenticado ligado.",
      "No Entra ID, registre um aplicativo com a permissão de aplicativo SMTP.SendAsApp (Office 365 Exchange Online) e dê o consentimento do administrador.",
      "No Exchange Online, cadastre o aplicativo com New-ServicePrincipal, usando o Object ID que aparece em Aplicativos empresariais.",
      "Dê a esse aplicativo acesso à caixa com Add-MailboxPermission e FullAccess.",
      "Preencha abaixo o endereço do token com o ID do seu diretório, o ID do aplicativo e o segredo do cliente.",
    ],
  },
  gmail: {
    label: "Gmail",
    steps: [
      "Ligue a verificação em duas etapas na conta que vai enviar.",
      "Crie uma senha de app na conta Google. Ela tem 16 letras.",
      "Use o endereço completo como usuário e a senha de app no lugar da senha normal.",
    ],
  },
  other: {
    label: "Outro servidor",
    steps: [
      "Peça ao responsável pelo e-mail o endereço do servidor, a porta e o tipo de segurança.",
      "Se o servidor libera pelo IP desta máquina, escolha Sem login.",
    ],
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
    tokenUrl: settings.oauth_token_url, clientId: settings.oauth_client_id, scope: settings.oauth_scope,
    codeMinutes: String(settings.code_minutes), codeAttempts: String(settings.code_attempts),
    resendSeconds: String(settings.resend_seconds),
  };
}

export function requestFrom(form: EmailForm): EmailSettingsRequest {
  const fromVault = form.authMode !== "none" && form.secretSource === "credential";
  const usernameFromVault = fromVault && form.credentialUsernameField !== "";
  return {
    host: form.host.trim(), port: Number(form.port), security: form.security,
    from_name: form.fromName.trim(), from_address: form.fromAddress.trim(),
    auth_mode: form.authMode, secret_source: form.secretSource,
    username: form.authMode === "none" || usernameFromVault ? null : form.username.trim() || null,
    secret: form.authMode === "none" || fromVault ? null : form.secret || null,
    credential_id: fromVault && form.credentialId ? Number(form.credentialId) : null,
    credential_username_field: usernameFromVault ? form.credentialUsernameField : null,
    credential_secret_field: fromVault ? form.credentialSecretField || null : null,
    oauth_token_url: form.tokenUrl.trim(), oauth_client_id: form.clientId.trim(), oauth_scope: form.scope.trim(),
    code_minutes: Number(form.codeMinutes), code_attempts: Number(form.codeAttempts),
    resend_seconds: Number(form.resendSeconds),
  };
}

export type EmailFormErrors = Partial<Record<keyof EmailForm, string>>;

const outside = (value: string, min: number, max: number) => {
  const number = Number(value);
  return !value.trim() || !Number.isInteger(number) || number < min || number > max
    ? `Use um número de ${min} a ${max}.` : undefined;
};

/** Só o que dá para dizer sem o servidor, que continua validando tudo. */
export function validate(form: EmailForm, hasStoredSecret: boolean): EmailFormErrors {
  const errors: EmailFormErrors = {
    host: form.host.trim() ? undefined : "Informe o servidor.",
    port: outside(form.port, 1, 65535),
    fromAddress: form.fromAddress.trim() ? undefined : "Informe o e-mail do remetente.",
    codeMinutes: outside(form.codeMinutes, 1, 60),
    codeAttempts: outside(form.codeAttempts, 3, 10),
    resendSeconds: outside(form.resendSeconds, 30, 600),
  };
  if (form.authMode !== "none") {
    if (form.security === "none") errors.security = "Com login, use STARTTLS ou SSL/TLS.";
    const fromVault = form.secretSource === "credential";
    if (fromVault && !form.credentialId) errors.credentialId = "Escolha a credencial.";
    if (fromVault && form.credentialId && !form.credentialSecretField) errors.credentialSecretField = "Escolha o campo.";
    if (!(fromVault && form.credentialUsernameField) && !form.username.trim()) errors.username = "Informe o usuário.";
    if (!fromVault && !form.secret && !hasStoredSecret) errors.secret = "Preencha este campo.";
  }
  if (form.authMode === "oauth") {
    if (!form.tokenUrl.trim().toLowerCase().startsWith("https://")) errors.tokenUrl = "Informe um endereço https://.";
    if (!form.clientId.trim()) errors.clientId = "Informe o ID do aplicativo.";
    if (!form.scope.trim()) errors.scope = "Informe o escopo.";
  }
  return Object.fromEntries(Object.entries(errors).filter(([, message]) => message));
}
