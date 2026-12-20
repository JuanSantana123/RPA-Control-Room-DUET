import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../context/useAuth";
import { t, type Locale } from "../../i18n/index.ts";
import { localeApi } from "../../services/localeApi";
import { getApiErrorMessage } from "../../utils/apiErrors";

/** Idioma padrão da empresa. Quem escolheu o próprio idioma não muda. */
export function useLocaleSettings() {
  const { applyDefaultLocale } = useAuth();
  const [defaultLocale, setDefaultLocale] = useState<Locale | null>(null);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    localeApi.readDefault(controller.signal)
      .then((locale) => { setDefaultLocale(locale); setLoadError(""); })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(getApiErrorMessage(error, t("Não foi possível carregar o idioma.")));
      });
    return () => controller.abort();
  }, [attempt]);

  const retry = useCallback(() => { setLoadError(""); setAttempt((value) => value + 1); }, []);

  const save = async (locale: Locale) => {
    const saved = await localeApi.saveDefault(locale);
    setDefaultLocale(saved);
    await applyDefaultLocale(saved);
  };

  return { defaultLocale, loadError, retry, save };
}
