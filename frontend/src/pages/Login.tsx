import { useMemo, useState } from "react";
import {
  Check, Clock, Copy, Download, Eye, EyeOff, KeyRound, LockKeyhole, MailCheck, MailWarning,
  ScanLine, ShieldCheck, UserRound,
} from "lucide-react";
import { AccessBrandPanel } from "../components/auth/AccessBrandPanel";
import { ProductMark } from "../components/brand/ProductMark";
import { ThemeSwitcher } from "../components/theme/ThemeSwitcher";
import { Button, IconButton } from "../components/ui/Button";
import { TextField } from "../components/ui/TextField";
import { useLogin, type AccessView } from "../hooks/auth/useLogin";
import { useLoginLocale } from "../hooks/auth/useLoginLocale";
import "../styles/login.css";
import { t } from "../i18n/index.ts";

const STEP_ORDER: AccessView[] = [
  "login",
  "password_change_required",
  "mfa_enrollment_required",
  "mfa_required",
  "recovery_codes_required",
];

function PasswordField(props: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  autoFocus?: boolean;
  describedBy?: string;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <TextField
      id={props.id}
      label={props.label}
      type={visible ? "text" : "password"}
      value={props.value}
      onChange={(event) => props.onChange(event.target.value)}
      autoComplete={props.autoComplete}
      aria-describedby={props.describedBy}
      leadingIcon={<LockKeyhole size={18} />}
      trailingAction={(
        <IconButton
          label={visible ? t("Ocultar senha") : t("Exibir senha")}
          icon={visible ? <EyeOff size={18} /> : <Eye size={18} />}
          size="sm"
          onClick={() => setVisible((current) => !current)}
          aria-pressed={visible}
        />
      )}
      containerClassName="access-field"
      required
      autoFocus={props.autoFocus}
    />
  );
}

function Progress({ view }: { view: AccessView }) {
  const index = Math.max(0, STEP_ORDER.indexOf(view));
  const stage = view === "mfa_required" || view === "email_code_required" ? 2 : Math.min(index, 3);
  return (
    <div className="access-progress" aria-label={t("Etapa {stage} de 4", { stage: stage + 1 })}>
      {[0, 1, 2, 3].map((value) => (
        <span key={value} className={value === stage ? "is-active" : value < stage ? "is-done" : ""} />
      ))}
    </div>
  );
}

function expiry(seconds: number) {
  const minutes = Math.max(1, Math.round(seconds / 60));
  return minutes === 1 ? "1 minuto" : t("{minutes} minutos", { minutes });
}

function ErrorMessage({ message }: { message: string }) {
  return message ? <div className="access-error" role="alert" aria-live="assertive">{message}</div> : null;
}

export default function Login() {
  const access = useLogin();
  useLoginLocale();
  const [copied, setCopied] = useState("");
  const qrSource = useMemo(
    () => access.setup?.qrSvg ? `data:image/svg+xml;charset=utf-8,${encodeURIComponent(access.setup.qrSvg)}` : "",
    [access.setup?.qrSvg],
  );

  const copyText = async (value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
      window.setTimeout(() => setCopied(""), 1800);
    } catch {
      setCopied("");
    }
  };

  const downloadRecoveryCodes = () => {
    const content = [t("SAVANNAZ Lion — códigos de recuperação"), "", ...access.recoveryCodes].join("\n");
    const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "savannaz-codigos-recuperacao.txt";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <main className="access-console">
      <AccessBrandPanel />
      <section className="access-workspace" aria-labelledby="access-title">
        <header className="access-workspace__header">
          <span>{t("Identidade e acesso")}</span>
          <ThemeSwitcher variant="labeled" />
        </header>
        <Progress view={access.view} />

        <div className="access-stage">
          {access.view === "login" && (
            <section className="access-view">
              <div className="access-view__meta">
                <span className="access-eyebrow">{t("Acesso seguro")}</span>
                <span className="access-secure"><LockKeyhole size={14} /> {t("Sessão protegida")}</span>
              </div>
              <h2 id="access-title" className="access-login-title"><ProductMark product="lion" size={48} />{t("Bem-vindo ao Lion.")}</h2>
              <p className="access-description">{t("Entre com as credenciais criadas durante a instalação do seu Control Room.")}</p>
              {access.sessionNotice && (
                <div className="access-notice" role="status"><Clock size={19} /><span><strong>{t("Sessão encerrada")}</strong>{access.sessionNotice}</span></div>
              )}
              <form onSubmit={access.handleLogin} noValidate>
                <TextField
                  id="username"
                  label={t("Usuário")}
                  value={access.username}
                  onChange={(event) => access.setUsername(event.target.value)}
                  autoComplete="username"
                  leadingIcon={<UserRound size={18} />}
                  containerClassName="access-field"
                  required
                  autoFocus
                />
                <PasswordField
                  id="password"
                  label={t("Senha")}
                  value={access.password}
                  onChange={access.setPassword}
                  autoComplete="current-password"
                />
                <ErrorMessage message={access.errorMessage} />
                <Button type="submit" variant="primary" size="lg" fullWidth busy={access.isSubmitting} loadingLabel={t("Autenticando")} disabled={!access.username.trim() || !access.password}>
                  {t("Entrar com segurança")}
                </Button>
              </form>
              <div className="access-help"><span>{t("Primeiro acesso? Use a credencial do resumo da instalação.")}</span><button type="button">{t("Preciso de ajuda")}</button></div>
            </section>
          )}

          {access.view === "password_change_required" && (
            <section className="access-view">
              <span className="access-eyebrow">{t("Primeiro acesso · 1 de 2")}</span>
              <h2 id="access-title">{t("Proteja sua conta.")}</h2>
              <p className="access-description">{t("A senha temporária funcionou. Agora defina uma senha pessoal antes de continuar.")}</p>
              <div className="access-notice"><KeyRound size={19} /><span><strong>{t("Troca obrigatória")}</strong>{t("A senha gerada pelo instalador será invalidada imediatamente.")}</span></div>
              <form onSubmit={access.handlePasswordChange} noValidate>
                <PasswordField id="new-password" label={t("Nova senha")} value={access.newPassword} onChange={access.setNewPassword} autoComplete="new-password" describedBy="first-access-password-requirements" autoFocus />
                <div className="access-requirements" id="first-access-password-requirements">
                  {access.passwordRequirements.map(({ label, met }) => (
                    <span key={label} className={met ? "is-valid" : ""}>
                      <Check size={13} aria-hidden="true" /> {label}
                      <span className="sr-only">{met ? " (atendido)" : " (pendente)"}</span>
                    </span>
                  ))}
                </div>
                <PasswordField id="password-confirmation" label={t("Confirmar nova senha")} value={access.confirmation} onChange={access.setConfirmation} autoComplete="new-password" />
                <ErrorMessage message={access.errorMessage} />
                <Button type="submit" variant="primary" size="lg" fullWidth busy={access.isSubmitting} disabled={!access.canChangePassword}>{t("Salvar e continuar")}</Button>
              </form>
            </section>
          )}

          {(access.view === "mfa_enrollment_required" || access.view === "mfa_required") && (
            <section className="access-view">
              <span className="access-eyebrow">{access.view === "mfa_enrollment_required" ? t("Primeiro acesso · 2 de 2") : t("Verificação em duas etapas")}</span>
              <h2 id="access-title">{access.view === "mfa_enrollment_required" ? t("Adicione uma segunda camada.") : t("Confirme que é você.")}</h2>
              <p className="access-description">{t("Use um aplicativo autenticador compatível com TOTP. O código funciona mesmo sem internet.")}</p>
              {access.view === "mfa_enrollment_required" && (
                <div className="access-enrollment">
                  <div className="access-qr">{qrSource ? <img src={qrSource} alt={t("QR Code para configurar o autenticador")} /> : <span className="ui-button__spinner" aria-label={t("Preparando QR Code")} />}</div>
                  <div><h3>{t("Escaneie o QR Code")}</h3><p>{t("No autenticador, adicione uma conta e aponte a câmera para o código.")}</p>
                    <div className="access-secret"><code>{access.setup?.secret || t("Preparando…")}</code><IconButton label={t("Copiar chave manual")} icon={copied === "secret" ? <Check size={17} /> : <Copy size={17} />} size="sm" onClick={() => access.setup && copyText(access.setup.secret, "secret")} /></div>
                  </div>
                </div>
              )}
              <form onSubmit={access.handleMfa} noValidate>
                <TextField
                  id="totp-code"
                  label={access.recoveryMode ? t("Código de recuperação") : t("Código de verificação")}
                  value={access.code}
                  onChange={(event) => access.setCode(access.recoveryMode ? event.target.value.toUpperCase().slice(0, 16) : event.target.value.replace(/\D/g, "").slice(0, 6))}
                  inputMode={access.recoveryMode ? "text" : "numeric"}
                  autoComplete={access.recoveryMode ? "off" : "one-time-code"}
                  leadingIcon={access.recoveryMode ? <KeyRound size={18} /> : <ScanLine size={18} />}
                  containerClassName={`access-field ${access.recoveryMode ? "" : "access-code"}`}
                  required
                  autoFocus
                />
                <ErrorMessage message={access.errorMessage} />
                <Button type="submit" variant="primary" size="lg" fullWidth busy={access.isSubmitting} disabled={access.recoveryMode ? access.code.trim().length < 10 : access.code.length !== 6}>{t("Verificar e continuar")}</Button>
                {access.view === "mfa_required" && (
                  <button type="button" className="access-alternate" onClick={() => { access.setRecoveryMode(!access.recoveryMode); access.setCode(""); }}>
                    {access.recoveryMode ? t("Usar código do autenticador") : t("Usar um código de recuperação")}
                  </button>
                )}
              </form>
            </section>
          )}

          {access.view === "email_code_required" && access.emailCode && (
            <section className="access-view">
              <span className="access-eyebrow">{t("Verificação em duas etapas")}</span>
              <h2 id="access-title">{t("Confira seu e-mail.")}</h2>
              {access.emailCode.emailSent ? (
                <div className="access-notice access-notice--info" role="status">
                  <MailCheck size={19} aria-hidden="true" />
                  <span>
                    <strong>{t("Código enviado para {emailHint}", { emailHint: access.emailCode.emailHint })}</strong>
                    {t("Digite os 6 números. O código vale por {codeExpiresIn}. Se não achar, olhe a caixa de spam.", { codeExpiresIn: expiry(access.emailCode.codeExpiresIn) })}
                  </span>
                </div>
              ) : (
                <div className="access-notice" role="status">
                  <MailWarning size={19} aria-hidden="true" />
                  <span><strong>{t("O e-mail não saiu")}</strong>{access.emailCode.message}</span>
                </div>
              )}
              <form onSubmit={access.handleEmailCode} noValidate>
                <TextField
                  id="email-code"
                  label={access.recoveryMode ? t("Código de recuperação") : t("Código do e-mail")}
                  value={access.code}
                  onChange={(event) => access.setCode(access.recoveryMode ? event.target.value.toUpperCase().slice(0, 16) : event.target.value.replace(/\D/g, "").slice(0, 6))}
                  inputMode={access.recoveryMode ? "text" : "numeric"}
                  autoComplete={access.recoveryMode ? "off" : "one-time-code"}
                  leadingIcon={access.recoveryMode ? <KeyRound size={18} /> : <ScanLine size={18} />}
                  containerClassName={`access-field ${access.recoveryMode ? "" : "access-code"}`}
                  required
                  autoFocus
                />
                <ErrorMessage message={access.errorMessage} />
                <Button type="submit" variant="primary" size="lg" fullWidth busy={access.isSubmitting} disabled={access.recoveryMode ? access.code.trim().length < 10 : access.code.length !== 6}>{t("Verificar e continuar")}</Button>
                <button type="button" className="access-alternate" disabled={access.resendLeft > 0 || access.isResending} onClick={access.handleResendEmailCode}>
                  {access.isResending ? t("Enviando…") : access.resendLeft > 0 ? t("Reenviar código em {resendLeft} s", { resendLeft: access.resendLeft }) : t("Reenviar código")}
                </button>
                <button type="button" className="access-alternate" onClick={() => { access.setRecoveryMode(!access.recoveryMode); access.setCode(""); }}>
                  {access.recoveryMode ? t("Usar o código do e-mail") : t("Usar um código de recuperação")}
                </button>
              </form>
            </section>
          )}

          {access.view === "recovery_codes_required" && (
            <section className="access-view">
              <span className="access-eyebrow">{t("Recuperação protegida")}</span>
              <h2 id="access-title">{t("Guarde sua chave de retorno.")}</h2>
              <p className="access-description">{t("Cada código funciona uma única vez caso você perca o autenticador. Eles não serão exibidos novamente.")}</p>
              <div className="recovery-codes" aria-label={t("Códigos de recuperação")}>{access.recoveryCodes.map((value) => <code key={value}>{value}</code>)}</div>
              <div className="recovery-actions">
                <Button variant="secondary" onClick={() => copyText(access.recoveryCodes.join("\n"), "recovery")}><Copy size={16} /> {copied === "recovery" ? t("Copiados") : t("Copiar códigos")}</Button>
                <Button variant="secondary" onClick={downloadRecoveryCodes}><Download size={16} /> {t("Baixar arquivo")}</Button>
              </div>
              <label className="access-ack"><input type="checkbox" checked={access.recoveryAcknowledged} onChange={(event) => access.setRecoveryAcknowledged(event.target.checked)} /><span>{t("Confirmo que salvei os códigos em um local seguro.")}</span></label>
              <ErrorMessage message={access.errorMessage} />
              <Button variant="primary" size="lg" fullWidth busy={access.isSubmitting} disabled={!access.recoveryAcknowledged} onClick={access.handleRecoveryAcknowledgement}><ShieldCheck size={17} /> {t("Concluir proteção da conta")}</Button>
            </section>
          )}
        </div>
        <footer className="access-workspace__footer"><span>{t("SAVANNAZ Lion")}</span><span>{t("Segurança para ambientes soberanos")}</span></footer>
      </section>
    </main>
  );
}
