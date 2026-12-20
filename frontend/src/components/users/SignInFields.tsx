import { Mail } from "lucide-react";
import type { SecondFactor } from "../../types/users";
import PremiumSelect from "../ui/PremiumSelect";
import { TextField } from "../ui/TextField";
import { t } from "../../i18n/index.ts";

interface SignInFieldsProps {
  idPrefix: string;
  email: string;
  onEmailChange: (value: string) => void;
  secondFactor: SecondFactor;
  onSecondFactorChange: (value: SecondFactor) => void;
  /** null: ainda não se sabe se o envio de e-mail está pronto. */
  emailReady: boolean | null;
}

/** E-mail e segundo passo do login. Usado no cadastro e na edição. */
export function SignInFields({
  idPrefix, email, onEmailChange, secondFactor, onSecondFactorChange, emailReady,
}: SignInFieldsProps) {
  const blocked = emailReady === false;
  const hintId = `${idPrefix}-hint`;
  return (
    <>
      <TextField
        id={`${idPrefix}-email`}
        label="E-mail"
        type="email"
        autoComplete="off"
        placeholder="nome@empresa.com"
        maxLength={254}
        leadingIcon={<Mail size={17} />}
        value={email}
        onChange={(event) => onEmailChange(event.target.value)}
      />
      <div className="users-field-group">
        <label htmlFor={`${idPrefix}-factor`}>{t("Segundo passo do login")}</label>
        <PremiumSelect
          id={`${idPrefix}-factor`}
          value={secondFactor}
          aria-describedby={hintId}
          onChange={(event) => onSecondFactorChange(event.target.value as SecondFactor)}
        >
          <option value="totp">{t("Aplicativo autenticador")}</option>
          <option value="email" disabled={blocked && secondFactor !== "email"}>{t("Código por e-mail")}</option>
        </PremiumSelect>
      </div>
      <p className="users-sign-in-hint" id={hintId}>
        {blocked
          ? t("Para usar o código por e-mail, configure e teste o envio em Administração > Configurações.")
          : secondFactor === "email"
            ? t("Depois da senha, a pessoa digita o código que chega nesse e-mail.")
            : t("Depois da senha, a pessoa digita o código do aplicativo no celular. O e-mail é opcional.")}
      </p>
    </>
  );
}
