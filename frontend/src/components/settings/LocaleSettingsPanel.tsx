import { useState, type FormEvent } from "react";
import { Languages } from "lucide-react";
import { useAuth } from "../../context/useAuth";
import { useInteraction } from "../../context/useInteraction";
import { isLocale, LOCALE_NAMES, LOCALES, t, type Locale } from "../../i18n/index.ts";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { Button } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import PanelHeader from "../ui/PanelHeader";
import PremiumSelect from "../ui/PremiumSelect";

interface LocaleSettingsPanelProps {
  defaultLocale: Locale;
  canManage: boolean;
  onSave: (locale: Locale) => Promise<void>;
}

export default function LocaleSettingsPanel({ defaultLocale, canManage, onSave }: LocaleSettingsPanelProps) {
  const { user } = useAuth();
  const { notify } = useInteraction();
  const [chosen, setChosen] = useState<Locale>(defaultLocale);
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState("");
  const own = user?.locale;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setFailure("");
    try {
      await onSave(chosen);
      notify({ tone: "success", title: t("Idioma padrão salvo") });
    } catch (error) {
      setFailure(getApiErrorMessage(error, t("Não foi possível salvar o idioma.")));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="email-settings__form" onSubmit={submit}>
      <section className="email-settings__panel">
        <PanelHeader icon={<Languages />} title={t("Idioma padrão")} description={t("Vale para a tela de login e para quem não escolheu um idioma próprio.")} />
        <div className="email-settings__grid locale-settings__grid">
          <div className="ui-field">
            <label className="ui-field__label" htmlFor="default-locale">{t("Idioma")}</label>
            <PremiumSelect id="default-locale" aria-label={t("Idioma")} value={chosen} disabled={!canManage || saving}
              onChange={(event) => { if (isLocale(event.target.value)) setChosen(event.target.value); }}>
              {LOCALES.map((locale) => <option key={locale} value={locale}>{LOCALE_NAMES[locale]}</option>)}
            </PremiumSelect>
          </div>
          <p className="locale-settings__note">
            {own
              ? t("Você escolheu {language} no seu menu. O padrão não muda a sua tela.", { language: LOCALE_NAMES[own] })
              : t("Cada pessoa troca só o idioma dela no menu com o nome, no canto da tela. As outras veem o novo padrão quando recarregam a página.")}
          </p>
        </div>
      </section>
      {failure && <FeedbackBanner tone="error" title={t("O idioma não foi salvo")} message={failure} onDismiss={() => setFailure("")} />}
      {canManage && (
        <div className="email-settings__actions">
          <Button type="submit" variant="primary" busy={saving} disabled={chosen === defaultLocale}>{t("Salvar idioma")}</Button>
        </div>
      )}
    </form>
  );
}
