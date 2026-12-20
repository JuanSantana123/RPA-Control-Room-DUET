import { useState } from "react";
import api from "../../services/api";
import type { InitialPasswordResult, User } from "../../types/users";
import { t } from "../../i18n/index.ts";

export type InitialPasswordTarget = Pick<User, "id" | "name" | "username"> & { email?: string | null };

interface InitialPasswordDialogState {
  target: InitialPasswordTarget;
  /** Resultado da criação; vazio quando o diálogo só oferece as opções. */
  result: InitialPasswordResult | null;
}

interface UseInitialPasswordProps {
  canEdit: boolean;
  setError: (message: string) => void;
  setSuccess: (message: string) => void;
  reloadUsers: () => Promise<void>;
}

/** Senha inicial: o que aconteceu na criação e o reenvio. A senha só vive aqui enquanto o diálogo está aberto. */
export function useInitialPassword({ canEdit, setError, setSuccess, reloadUsers }: UseInitialPasswordProps) {
  const [dialog, setDialog] = useState<InitialPasswordDialogState | null>(null);

  const announceSent = (target: InitialPasswordTarget, hint: string) => setSuccess(
    t("Senha inicial de {name} enviada para {email}. Ela vale por 15 minutos.", { name: target.name, email: hint }),
  );

  const handleCreated = (target: InitialPasswordTarget, result: InitialPasswordResult | null) => {
    if (!result) return;
    if (result.delivery === "email_sent") announceSent(target, result.email_hint);
    else if (result.delivery === "shown" || canEdit) setDialog({ target, result });
    else setError(t("Usuário criado, mas o e-mail com a senha inicial não saiu. Peça a quem edita usuários para reenviar."));
  };

  const openInitialPassword = (user: User) => {
    setError("");
    setSuccess("");
    setDialog({ target: user, result: null });
  };

  /** Erros sobem para o diálogo, que mostra a mensagem sem fechar. */
  const issueInitialPassword = async (delivery: "email" | "show") => {
    if (!dialog) return;
    const { target } = dialog;
    const response = await api.post<{ initial_password: InitialPasswordResult }>(
      `/auth/users/${target.id}/initial-password`, { delivery },
    );
    const result = response.data.initial_password;
    if (result.delivery === "email_sent") {
      setDialog(null);
      announceSent(target, result.email_hint);
    } else {
      setDialog({ target, result });
    }
    await reloadUsers();
  };

  return {
    initialPasswordDialog: dialog,
    handleCreated,
    openInitialPassword,
    issueInitialPassword,
    closeInitialPassword: () => setDialog(null),
  };
}
