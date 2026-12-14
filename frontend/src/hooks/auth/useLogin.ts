import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/useAuth";
import type { AccessStep, MfaSetup } from "../../context/auth-context";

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
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const passwordRequirements = [
    { label: "12 ou mais caracteres", met: [...newPassword].length >= 12 },
    { label: "Maiúscula e minúscula", met: /\p{Uppercase}/u.test(newPassword) && /\p{Lowercase}/u.test(newPassword) },
    { label: "Número e símbolo", met: /\p{Nd}/u.test(newPassword) && /[^\p{L}\p{N}]/u.test(newPassword) },
    { label: "Até 72 bytes em UTF-8", met: Boolean(newPassword) && new TextEncoder().encode(newPassword).length <= 72 },
    { label: "Confirmação idêntica", met: Boolean(confirmation) && newPassword === confirmation },
  ];
  const canChangePassword = passwordRequirements.every(({ met }) => met);

  useEffect(() => {
    if (view !== "mfa_enrollment_required" || setup) return;
    auth.loadMfaSetup()
      .then(setSetup)
      .catch(() => setErrorMessage("Não foi possível preparar o autenticador. Entre novamente."));
  }, [auth, setup, view]);

  const moveTo = (nextStep: AccessStep, codes?: string[]) => {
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
      else if (result.nextStep) moveTo(result.nextStep);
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
        else moveTo(result.nextStep, result.recoveryCodes);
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
    errorMessage,
    sessionNotice: auth.sessionNotice,
    isSubmitting,
    handleLogin,
    handlePasswordChange,
    handleMfa,
    handleRecoveryAcknowledgement,
  };
}
