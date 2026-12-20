import { MailCheck } from "lucide-react";
import type { SecondFactor, User } from "../../types/users";
import { Button } from "../ui/Button";
import PanelHeader from "../ui/PanelHeader";
import { SignInFields } from "./SignInFields";
import { t } from "../../i18n/index.ts";

interface UserSignInPanelProps {
  user: User;
  email: string;
  setEmail: (value: string) => void;
  secondFactor: SecondFactor;
  setSecondFactor: (value: SecondFactor) => void;
  emailReady: boolean | null;
  saving: boolean;
  onCancel: () => void;
  onSave: () => void | Promise<void>;
}

export default function UserSignInPanel({
  user, email, setEmail, secondFactor, setSecondFactor, emailReady, saving, onCancel, onSave,
}: UserSignInPanelProps) {
  return (
    <section className="users-panel users-edit-panel">
      <PanelHeader
        icon={<MailCheck />}
        title={t("Forma de acesso")}
        description={t("E-mail e segundo passo do login de {name}. Vale na próxima entrada.", { name: user.name })}
      />
      <form
        className="users-edit-content"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void onSave();
        }}
      >
        <div className="users-form-grid">
          <SignInFields
            idPrefix="edit-user-sign-in"
            email={email}
            onEmailChange={setEmail}
            secondFactor={secondFactor}
            onSecondFactorChange={setSecondFactor}
            emailReady={emailReady}
          />
        </div>
        <div className="users-edit-actions users-sign-in-actions">
          <Button variant="secondary" disabled={saving} onClick={onCancel}>{t("Cancelar")}</Button>
          <Button type="submit" variant="primary" busy={saving}>{t("Salvar forma de acesso")}</Button>
        </div>
      </form>
    </section>
  );
}
