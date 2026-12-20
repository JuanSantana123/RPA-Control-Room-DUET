import { useCallback, useEffect, useState } from "react";
import { emailSettingsApi } from "../../services/emailSettingsApi";
import type { EmailSettings, EmailSettingsRequest } from "../../types/emailSettings";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { t } from "../../i18n/index.ts";

/** Configuração do envio de e-mail. Sem polling: é um formulário aberto. */
export function useEmailSettings() {
  const [settings, setSettings] = useState<EmailSettings | null>(null);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    emailSettingsApi.read(controller.signal)
      .then((data) => { setSettings(data); setLoadError(""); })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(getApiErrorMessage(error, t("Não foi possível carregar a configuração de e-mail.")));
      });
    return () => controller.abort();
  }, [attempt]);

  const retry = useCallback(() => { setLoadError(""); setAttempt((value) => value + 1); }, []);

  const save = useCallback(async (request: EmailSettingsRequest) => {
    const saved = await emailSettingsApi.save(request);
    setSettings(saved);
    return saved;
  }, []);

  const sendTest = useCallback(async (to: string) => {
    const result = await emailSettingsApi.sendTest(to);
    setSettings((current) => current && { ...current, ready: true, tested_at: result.tested_at });
    return result.message;
  }, []);

  return { settings, loadError, retry, save, sendTest };
}
