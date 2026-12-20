import { useEffect } from "react";
import { rememberedLocale, setLocale } from "../../i18n/index.ts";
import { localeApi } from "../../services/localeApi";

/** Antes de entrar: a última escolha feita neste navegador ou o padrão da empresa. */
export function useLoginLocale(): void {
  useEffect(() => {
    if (rememberedLocale().source === "user") return;
    const controller = new AbortController();
    localeApi.readPublic(controller.signal)
      .then((locale) => { if (!controller.signal.aborted) return setLocale(locale, "default"); })
      .catch(() => undefined); // sem resposta, a tela segue no idioma em que está
    return () => controller.abort();
  }, []);
}
