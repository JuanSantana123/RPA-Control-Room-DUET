import { useEffect, useState } from "react";
import { useAuth } from "../../context/useAuth";
import api from "../../services/api";
import type { SecondFactor, User } from "../../types/users";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { t } from "../../i18n/index.ts";

interface UseUserSignInProps {
  setError: (message: string) => void;
  setSuccess: (message: string) => void;
  reloadUsers: () => Promise<void>;
}

/** Edição do e-mail e do segundo passo do login de um usuário. */
export function useUserSignIn({ setError, setSuccess, reloadUsers }: UseUserSignInProps) {
  const { can } = useAuth();
  const canViewUsers = can("Users:view");
  const [signInUser, setSignInUser] = useState<User | null>(null);
  const [email, setEmail] = useState("");
  const [secondFactor, setSecondFactor] = useState<SecondFactor>("totp");
  const [saving, setSaving] = useState(false);
  const [emailReady, setEmailReady] = useState<boolean | null>(null);

  useEffect(() => {
    if (!canViewUsers) return;
    let current = true;
    // Sem resposta, a opção fica aberta e quem decide é o servidor.
    api.get<{ ready: boolean }>("/settings/email/status")
      .then((response) => { if (current && typeof response.data.ready === "boolean") setEmailReady(response.data.ready); })
      .catch(() => undefined);
    return () => { current = false; };
  }, [canViewUsers]);

  const startSignInEdit = (user: User) => {
    setSignInUser(user);
    setEmail(user.email ?? "");
    setSecondFactor(user.second_factor ?? "totp");
    setError("");
    setSuccess("");
  };

  const cancelSignInEdit = () => setSignInUser(null);

  const saveSignIn = async () => {
    if (!signInUser || saving) return;
    setError("");
    setSuccess("");
    if (secondFactor === "email" && !email.trim()) {
      setError(t("Informe o e-mail que vai receber o código."));
      return;
    }
    setSaving(true);
    try {
      await api.patch(`/auth/users/${signInUser.id}/sign-in`, {
        email: email.trim() || null,
        second_factor: secondFactor,
      });
      setSignInUser(null);
      await reloadUsers();
      setSuccess(t("Forma de acesso de {name} atualizada.", { name: signInUser.name }));
    } catch (error) {
      setError(getApiErrorMessage(error, t("Não foi possível alterar a forma de acesso.")));
    } finally {
      setSaving(false);
    }
  };

  return {
    signInUser, startSignInEdit, cancelSignInEdit, saveSignIn,
    signInEmail: email, setSignInEmail: setEmail,
    signInFactor: secondFactor, setSignInFactor: setSecondFactor,
    savingSignIn: saving, emailReady,
  };
}
