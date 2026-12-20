import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/useAuth";
import type { AccessStep, EmailCodeState, MfaSetup } from "../../context/auth-context";
import { t } from "../../i18n/index.ts";

export type AccessView = "login" | AccessStep;

export function useLogin() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [view, setView] = useState<AccessView>("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [code, setCode] = useState("");
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [recoveryAcknowledged, setRecoveryAcknowledged] = useState(false);
  const [emailCode, setEmailCode] = useState<EmailCodeState | null>(null);
  const [resendAt, setResendAt] = useState(0);
  const [resendLeft, setResendLeft] = useState(0);
  const [isResending, setIsResending] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const passwordRequirements = [
    { label: t("12 ou mais caracteres"), met: [...newPassword].length >= 12 },
    { label: t("Maiúscula e minúscula"), met: /\p{Uppercase}/u.test(newPassword) && /\p{Lowercase}/u.test(newPassword) },
    { label: t("Número e símbolo"), met: /\p{Nd}/u.test(newPassword) && /[^\p{L}\p{N}]/u.test(newPassword) },
    { label: t("Até 72 bytes em UTF-8"), met: Boolean(newPassword) && new TextEncoder().encode(newPassword).length <= 72 },
    { label: t("Confirmação idêntica"), met: Boolean(confirmation) && newPassword === confirmation },
  ];
  const canChangePassword = passwordRequirements.every(({ met }) => met);

  useEffect(() => {
    if (view !== "mfa_enrollment_required" || setup) return;
    auth.loadMfaSetup()
      .then(setSetup)
      .catch(() => setErrorMessage(t("Não foi possível preparar o autenticador. Entre novamente.")));
  }, [auth, setup, view]);

  // Conta pelo relógio, para a espera não atrasar com a aba em segundo plano.
  useEffect(() => {
    if (!resendAt) return;
    const timer = window.setInterval(() => {
      const left = Math.max(0, Math.ceil((resendAt - Date.now()) / 1000));
      setResendLeft(left);
      if (!left) window.clearInterval(timer);
    }, 500);
    return () => window.clearInterval(timer);
  }, [resendAt]);

  const showEmailCode = (state?: EmailCodeState) => {
    if (!state) return;
    setEmailCode(state);
    setResendLeft(state.resendIn);
    setResendAt(Date.now() + state.resendIn * 1000);
  };

  const moveTo = (nextStep: AccessStep, codes?: string[], email?: EmailCodeState) => {
    showEmailCode(email);
    setRecoveryMode(false);
    setErrorMessage("");
    setCode("");
    setView(nextStep);
    if (codes) setRecoveryCodes(codes);
  };

  const handleLogin = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;
    setErrorMessage("");
    setIsSubmitting(true);
    try {
      const result = await auth.login(username.trim(), password);
      if (!result.ok) setErrorMessage(result.failure.message);
      else if (result.nextStep) moveTo(result.nextStep, undefined, result.emailCode);
      else navigate("/");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handlePasswordChange = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting || !canChangePassword) return;
    setErrorMessage("");
    setIsSubmitting(true);
    try {
      const result = await auth.changeInitialPassword(newPassword, confirmation);
      if (!result.ok) setErrorMessage(result.message);
      else {
        setNewPassword("");
        setConfirmation("");
        if (result.authenticated) navigate("/");
        else moveTo(result.nextStep, result.recoveryCodes, result.emailCode);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleMfa = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const normalized = recoveryMode ? code.trim() : code.replace(/\D/g, "");
    if (isSubmitting || (recoveryMode ? normalized.length < 10 : normalized.length !== 6)) return;
    setErrorMessage("");
    setIsSubmitting(true);
    try {
      const result = view === "mfa_enrollment_required"
        ? await auth.confirmMfaEnrollment(normalized)
        : await auth.verifyMfa(normalized);
      if (!result.ok) setErrorMessage(result.message);
      else if (result.authenticated) navigate("/");
      else moveTo(result.nextStep, result.recoveryCodes);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleEmailCode = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const typed = code.trim();
    if (isSubmitting || isResending || (recoveryMode ? typed.length < 10 : typed.length !== 6)) return;
    setErrorMessage("");
    setIsSubmitting(true);
    try {
      const result = await auth.verifyEmailCode(typed);
      if (!result.ok) setErrorMessage(result.message);
      else if (result.authenticated) navigate("/");
      else moveTo(result.nextStep, result.recoveryCodes, result.emailCode);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResendEmailCode = async () => {
    if (isSubmitting || isResending || resendLeft > 0) return;
    setErrorMessage("");
    setIsResending(true);
    try {
      const result = await auth.resendEmailCode();
      if (!result.ok) setErrorMessage(result.message);
      else if (result.authenticated) navigate("/");
      else moveTo(result.nextStep, result.recoveryCodes, result.emailCode);
    } finally {
      setIsResending(false);
    }
  };

  const handleRecoveryAcknowledgement = async () => {
    if (!recoveryAcknowledged || isSubmitting) return;
    setIsSubmitting(true);
    setErrorMessage("");
    try {
      const result = await auth.acknowledgeRecoveryCodes();
      if (!result.ok) setErrorMessage(result.message);
      else if (result.authenticated) navigate("/");
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    view,
    username, setUsername,
    password, setPassword,
    newPassword,
    setNewPassword: (value: string) => { setNewPassword(value); setErrorMessage(""); },
    confirmation,
    setConfirmation: (value: string) => { setConfirmation(value); setErrorMessage(""); },
    passwordRequirements,
    canChangePassword,
    code, setCode,
    recoveryMode, setRecoveryMode,
    setup,
    recoveryCodes,
    recoveryAcknowledged, setRecoveryAcknowledged,
    emailCode,
    resendLeft,
    isResending,
    errorMessage,
    sessionNotice: auth.sessionNotice,
    isSubmitting,
    handleLogin,
    handlePasswordChange,
    handleMfa,
    handleEmailCode,
    handleResendEmailCode,
    handleRecoveryAcknowledgement,
  };
}
