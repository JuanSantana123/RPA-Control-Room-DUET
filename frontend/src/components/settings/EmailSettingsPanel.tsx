// Aba E-mail das Configurações: o e-mail que a própria ferramenta usa para
// enviar, hoje o código do login. O segredo nunca volta do servidor.
import { KeyRound, Mail, Send, Server, TimerReset } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { useInteraction } from "../../context/useInteraction";
import type { EmailAuthMode, EmailSecretSource, EmailSecurity, EmailSettings, EmailSettingsRequest } from "../../types/emailSettings";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { formatVariableDate } from "../variables/variableFormat";
import { Button } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import PanelHeader from "../ui/PanelHeader";
import PremiumSelect from "../ui/PremiumSelect";
import { TextField } from "../ui/TextField";
import { applyPreset, formFrom, presetOf, PRESETS, requestFrom, usernameIsLinked, validate, type EmailForm, type EmailFormErrors, type EmailPreset } from "./emailForm";
import { t } from "../../i18n/index.ts";

interface EmailSettingsPanelProps {
  settings: EmailSettings;
  canManage: boolean;
  onSave: (request: EmailSettingsRequest) => Promise<EmailSettings>;
  onTest: (to: string) => Promise<string>;
}

interface ChoiceProps {
  id: string;
  label: string;
  value: string;
  disabled: boolean;
  description?: string;
  error?: string;
  onChange: (value: string) => void;
  children: ReactNode;
}

function Choice({ id, label, value, disabled, description, error, onChange, children }: ChoiceProps) {
  return (
    <div className="ui-field">
      <label className="ui-field__label" htmlFor={id}>{label}</label>
      {description && <span className="ui-field__description">{description}</span>}
      <PremiumSelect id={id} aria-label={label} value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
        {children}
      </PremiumSelect>
      {error && <span className="ui-field__error" role="alert">{error}</span>}
    </div>
  );
}

function statusOf(settings: EmailSettings) {
  if (!settings.configured) {
    return { tone: "info" as const, title: t("Envio não configurado"), message: t("Escolha o provedor, salve e envie um teste. Só depois o código por e-mail pode ser usado no login.") };
  }
  if (!settings.ready) {
    return { tone: "warning" as const, title: t("Falta testar o envio"), message: t("A configuração está salva. Envie um teste para liberar o código por e-mail no login.") };
  }
  return { tone: "success" as const, title: t("Envio pronto"), message: t("Último teste com sucesso em {tested_at}.", { tested_at: formatVariableDate(settings.tested_at) }) };
}

export default function EmailSettingsPanel({ settings, canManage, onSave, onTest }: EmailSettingsPanelProps) {
  const { notify } = useInteraction();
  const [form, setForm] = useState<EmailForm>(() => formFrom(settings));
  const [preset, setPreset] = useState<EmailPreset>(() => presetOf(formFrom(settings)));
  const [errors, setErrors] = useState<EmailFormErrors>({});
  const [failure, setFailure] = useState("");
  const [saving, setSaving] = useState(false);
  const [testTo, setTestTo] = useState("");
  const [testing, setTesting] = useState(false);
  const [testFailure, setTestFailure] = useState("");

  const locked = !canManage || saving;
  const dirty = JSON.stringify(form) !== JSON.stringify(formFrom(settings));
  const status = statusOf(settings);
  const people = settings.users_by_email;
  const fromVault = form.secretSource === "credential";
  const fromVariable = form.secretSource === "variable";
  const oauth = form.authMode === "oauth";
  const secretLabel = oauth ? t("Segredo do cliente") : t("Senha");
  const credential = settings.credentials.find((item) => String(item.id) === form.credentialId);
  // Sem acesso ao Cofre, a lista vem vazia: a escolha atual continua visível.
  const credentialFields = credential?.fields
    ?? [form.credentialUsernameField, form.credentialSecretField].filter(Boolean);

  // Sem acesso às Variáveis, a lista também vem vazia: a escolha atual continua visível.
  const variableNames = [...new Set([...settings.variables.map((item) => item.name), form.usernameVariable, form.secretVariable].filter(Boolean))];
  const secretIsVisible = settings.variables.some((item) => item.name === form.secretVariable && !item.hidden);

  const change = (patch: Partial<EmailForm>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors((current) => Object.fromEntries(Object.entries(current).filter(([field]) => !(field in patch))));
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (locked) return;
    const found = validate(form, settings.has_secret);
    setErrors(found);
    setFailure("");
    if (Object.keys(found).length) {
      setFailure(t("Confira os campos marcados."));
      return;
    }
    setSaving(true);
    try {
      const saved = await onSave(requestFrom(form));
      setForm(formFrom(saved));
      notify({ tone: "success", title: t("Configuração salva"), message: saved.ready ? t("O envio continua pronto.") : t("Agora envie um teste.") });
    } catch (error) {
      setFailure(getApiErrorMessage(error, t("Não foi possível salvar a configuração.")));
    } finally {
      setSaving(false);
    }
  };

  const sendTest = async (event: FormEvent) => {
    event.preventDefault();
    setTestFailure("");
    if (!testTo.trim()) {
      setTestFailure(t("Informe quem vai receber o teste."));
      return;
    }
    setTesting(true);
    try {
      const message = await onTest(testTo.trim());
      notify({ tone: "success", title: t("Teste enviado"), message });
    } catch (error) {
      setTestFailure(getApiErrorMessage(error, t("Não foi possível enviar o teste.")));
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="email-settings">
      <FeedbackBanner
        tone={status.tone}
        title={status.title}
        message={status.message}
        hint={people ? (people === 1 ? t("1 pessoa entra com código por e-mail. Se o envio parar, elas não conseguem entrar sem um código de recuperação.") : t("{people} pessoas entram com código por e-mail. Se o envio parar, elas não conseguem entrar sem um código de recuperação.", { people })) : undefined}
      />

      <form className="email-settings__form" noValidate onSubmit={save}>
        <section className="email-settings__panel">
          <PanelHeader icon={<Server />} title={t("Servidor de envio")} description={t("Por onde a ferramenta manda os e-mails dela.")} />
          <div className="email-settings__grid">
            <Choice id="email-preset" label={t("Provedor")} value={preset} disabled={locked}
              onChange={(value) => { setPreset(value as EmailPreset); setErrors({}); setForm((current) => applyPreset(current, value as EmailPreset)); }}>
              {Object.entries(PRESETS).map(([id, item]) => <option key={id} value={id}>{item.label}</option>)}
            </Choice>
            <TextField id="email-host" label={t("Servidor")} placeholder="smtp.empresa.com" maxLength={255} spellCheck={false} autoComplete="off" disabled={locked}
              value={form.host} error={errors.host} onChange={(event) => change({ host: event.target.value })} />
            <TextField id="email-port" label={t("Porta")} inputMode="numeric" maxLength={5} disabled={locked}
              value={form.port} error={errors.port} onChange={(event) => change({ port: event.target.value })} />
            <Choice id="email-security" label={t("Segurança")} value={form.security} disabled={locked} error={errors.security}
              onChange={(value) => change({ security: value as EmailSecurity })}>
              <option value="starttls">{t("STARTTLS (porta 587)")}</option>
              <option value="ssl">{t("SSL/TLS (porta 465)")}</option>
              <option value="none">{t("Sem criptografia")}</option>
            </Choice>
          </div>
          <details className="email-settings__steps">
            <summary>{t("Como preparar: {label}", { label: PRESETS[preset].label })}</summary>
            <ol>{PRESETS[preset].steps.map((step) => <li key={step}>{step}</li>)}</ol>
          </details>
        </section>

        <section className="email-settings__panel">
          <PanelHeader icon={<Mail />} title={t("Remetente")} description={t("Quem aparece como autor do e-mail.")} />
          <div className="email-settings__grid email-settings__grid--two">
            <TextField id="email-from-name" label={t("Nome")} placeholder="SAVANNAZ" maxLength={120} disabled={locked}
              value={form.fromName} onChange={(event) => change({ fromName: event.target.value })} />
            <TextField id="email-from-address" label="E-mail" type="email" placeholder="automacoes@empresa.com" maxLength={254} autoComplete="off" disabled={locked}
              value={form.fromAddress} error={errors.fromAddress} onChange={(event) => change({ fromAddress: event.target.value })} />
          </div>
        </section>

        <section className="email-settings__panel">
          <PanelHeader icon={<KeyRound />} title={t("Login no servidor")} description={t("Digite aqui ou use uma credencial do Cofre ou variáveis globais.")} />
          <div className="email-settings__grid email-settings__grid--two">
            <Choice id="email-auth-mode" label={t("Tipo de login")} value={form.authMode} disabled={locked}
              onChange={(value) => change({ authMode: value as EmailAuthMode, secret: "" })}>
              <option value="password">{t("Usuário e senha")}</option>
              <option value="oauth">{t("OAuth (aplicativo)")}</option>
              <option value="none">{t("Sem login")}</option>
            </Choice>
            {form.authMode !== "none" && (
              <Choice id="email-secret-source" label={t("De onde vem")} value={form.secretSource} disabled={locked}
                onChange={(value) => change({ secretSource: value as EmailSecretSource, secret: "" })}>
                <option value="typed">{t("Digitar aqui")}</option>
                <option value="credential">{t("Credencial do Cofre")}</option>
                <option value="variable">{t("Variável global")}</option>
              </Choice>
            )}
            {form.authMode !== "none" && fromVault && (
              <>
                <Choice id="email-credential" label={t("Credencial")} value={form.credentialId} disabled={locked} error={errors.credentialId}
                  description={settings.credentials.length ? undefined : t("Nenhuma credencial disponível para você no Cofre.")}
                  onChange={(value) => change({ credentialId: value, credentialUsernameField: "", credentialSecretField: "" })}>
                  <option value="">{t("Escolha")}</option>
                  {form.credentialId && !credential && <option value={form.credentialId}>{t("Credencial atual")}</option>}
                  {settings.credentials.map((item) => <option key={item.id} value={String(item.id)}>{item.name}</option>)}
                </Choice>
                <Choice id="email-credential-secret" label={oauth ? t("Campo com o segredo") : t("Campo com a senha")} value={form.credentialSecretField}
                  disabled={locked || !form.credentialId} error={errors.credentialSecretField}
                  onChange={(value) => change({ credentialSecretField: value })}>
                  <option value="">{t("Escolha")}</option>
                  {credentialFields.map((field) => <option key={field} value={field}>{field}</option>)}
                </Choice>
                <Choice id="email-credential-username" label={t("Campo com o usuário")} value={form.credentialUsernameField}
                  disabled={locked || !form.credentialId}
                  onChange={(value) => change({ credentialUsernameField: value })}>
                  <option value="">{t("Digitar o usuário")}</option>
                  {credentialFields.map((field) => <option key={field} value={field}>{field}</option>)}
                </Choice>
              </>
            )}
            {form.authMode !== "none" && fromVariable && (
              <>
                <Choice id="email-variable-secret" label={oauth ? t("Variável com o segredo") : t("Variável com a senha")} value={form.secretVariable}
                  disabled={locked} error={errors.secretVariable}
                  description={settings.variables.length
                    ? secretIsVisible ? t("O valor desta variável aparece na tela de Variáveis. Para proteger, deixe-a escondida.") : undefined
                    : t("Nenhuma variável disponível para você.")}
                  onChange={(value) => change({ secretVariable: value })}>
                  <option value="">{t("Escolha")}</option>
                  {variableNames.map((name) => <option key={name} value={name}>{name}</option>)}
                </Choice>
                <Choice id="email-variable-username" label={t("Variável com o usuário")} value={form.usernameVariable} disabled={locked}
                  onChange={(value) => change({ usernameVariable: value })}>
                  <option value="">{t("Digitar o usuário")}</option>
                  {variableNames.map((name) => <option key={name} value={name}>{name}</option>)}
                </Choice>
              </>
            )}
            {form.authMode !== "none" && !usernameIsLinked(form) && (
              <TextField id="email-username" label={oauth ? t("Caixa que envia") : t("Usuário")} placeholder="automacoes@empresa.com" maxLength={254} autoComplete="off" spellCheck={false} disabled={locked}
                value={form.username} error={errors.username} onChange={(event) => change({ username: event.target.value })} />
            )}
            {form.authMode !== "none" && !fromVault && !fromVariable && (
              <TextField id="email-secret" label={secretLabel} type="password" autoComplete="new-password" spellCheck={false} maxLength={2000} disabled={locked}
                placeholder={settings.has_secret ? t("Guardado. Preencha só para trocar.") : undefined}
                value={form.secret} error={errors.secret} onChange={(event) => change({ secret: event.target.value })} />
            )}
            {oauth && (
              <>
                <TextField id="email-client-id" label={t("ID do aplicativo (cliente)")} maxLength={255} autoComplete="off" spellCheck={false} disabled={locked}
                  value={form.clientId} error={errors.clientId} onChange={(event) => change({ clientId: event.target.value })} />
                <TextField id="email-token-url" label={t("Endereço do token")} placeholder="https://login.microsoftonline.com/ID-DO-DIRETORIO/oauth2/v2.0/token" maxLength={500} autoComplete="off" spellCheck={false} disabled={locked}
                  value={form.tokenUrl} error={errors.tokenUrl} onChange={(event) => change({ tokenUrl: event.target.value })} />
                <TextField id="email-scope" label={t("Escopo")} maxLength={500} autoComplete="off" spellCheck={false} disabled={locked}
                  value={form.scope} error={errors.scope} onChange={(event) => change({ scope: event.target.value })} />
              </>
            )}
          </div>
        </section>

        <section className="email-settings__panel">
          <PanelHeader icon={<TimerReset />} title={t("Código do login")} description={t("Regras do código que a pessoa recebe.")} />
          <div className="email-settings__grid email-settings__grid--three">
            <TextField id="email-code-minutes" label={t("Validade (minutos)")} inputMode="numeric" maxLength={2} disabled={locked}
              value={form.codeMinutes} error={errors.codeMinutes} onChange={(event) => change({ codeMinutes: event.target.value })} />
            <TextField id="email-code-attempts" label={t("Tentativas por código")} inputMode="numeric" maxLength={2} disabled={locked}
              value={form.codeAttempts} error={errors.codeAttempts} onChange={(event) => change({ codeAttempts: event.target.value })} />
            <TextField id="email-resend-seconds" label={t("Espera para reenviar (segundos)")} inputMode="numeric" maxLength={3} disabled={locked}
              value={form.resendSeconds} error={errors.resendSeconds} onChange={(event) => change({ resendSeconds: event.target.value })} />
          </div>
        </section>

        {failure && <FeedbackBanner tone="error" title={t("A configuração não foi salva")} message={failure} onDismiss={() => setFailure("")} />}
        {canManage && (
          <div className="email-settings__actions">
            <Button variant="secondary" disabled={!dirty || saving}
              onClick={() => { const saved = formFrom(settings); setForm(saved); setPreset(presetOf(saved)); setErrors({}); setFailure(""); }}>
              {t("Descartar mudanças")}
            </Button>
            <Button type="submit" variant="primary" busy={saving} disabled={!dirty}>{t("Salvar configuração")}</Button>
          </div>
        )}
      </form>

      {canManage && (
        <form className="email-settings__panel" noValidate onSubmit={sendTest}>
          <PanelHeader icon={<Send />} title={t("Teste de envio")}
            description={dirty ? t("Salve as mudanças antes de testar.") : t("Manda um e-mail de verdade com a configuração salva.")} />
          <div className="email-settings__test">
            <TextField id="email-test-to" label={t("Enviar para")} type="email" placeholder={t("voce@empresa.com")} maxLength={254} autoComplete="off"
              disabled={testing} value={testTo} onChange={(event) => setTestTo(event.target.value)} />
            <Button type="submit" variant="secondary" busy={testing} disabled={dirty || !settings.configured}>{t("Enviar teste")}</Button>
          </div>
          {testFailure && <FeedbackBanner tone="error" title={t("O teste não foi enviado")} message={testFailure} onDismiss={() => setTestFailure("")} />}
        </form>
      )}
    </div>
  );
}
