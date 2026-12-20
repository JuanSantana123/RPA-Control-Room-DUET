export type EmailSecurity = "starttls" | "ssl" | "none";
export type EmailAuthMode = "none" | "password" | "oauth";
export type EmailSecretSource = "typed" | "credential" | "variable";

export interface EmailCredentialOption {
  id: number;
  name: string;
  fields: string[];
}

export interface EmailVariableOption {
  name: string;
  hidden: boolean;
}

interface EmailSettingsValues {
  host: string;
  port: number;
  security: EmailSecurity;
  from_name: string;
  from_address: string;
  auth_mode: EmailAuthMode;
  secret_source: EmailSecretSource;
  credential_id: number | null;
  credential_username_field: string | null;
  credential_secret_field: string | null;
  username_variable: string | null;
  secret_variable: string | null;
  oauth_token_url: string;
  oauth_client_id: string;
  oauth_scope: string;
  code_minutes: number;
  code_attempts: number;
  resend_seconds: number;
}

/** GET/PUT /settings/email. O segredo nunca volta: só se sabe se existe. */
export interface EmailSettings extends EmailSettingsValues {
  configured: boolean;
  ready: boolean;
  username: string;
  has_secret: boolean;
  tested_at: string | null;
  updated_at: string | null;
  users_by_email: number;
  credentials: EmailCredentialOption[];
  variables: EmailVariableOption[];
}

export interface EmailSettingsRequest extends EmailSettingsValues {
  username: string | null;
  /** null mantém o segredo guardado. */
  secret: string | null;
}

export interface EmailTestResult {
  status: "success";
  message: string;
  tested_at: string;
}
