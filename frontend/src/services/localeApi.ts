import api from "./api";
import type { Locale } from "../i18n/index.ts";

/** Idioma da interface: padrão da empresa e escolha de cada pessoa. */
export const localeApi = {
  /** Público: usado na tela de login. */
  async readPublic(signal?: AbortSignal): Promise<Locale> {
    return (await api.get<{ default_locale: Locale }>("/auth/locale", { signal })).data.default_locale;
  },
  async choose(locale: Locale): Promise<void> {
    await api.put("/auth/me/locale", { locale });
  },
  async readDefault(signal?: AbortSignal): Promise<Locale> {
    return (await api.get<{ default_locale: Locale }>("/settings/locale", { signal })).data.default_locale;
  },
  async saveDefault(locale: Locale): Promise<Locale> {
    return (await api.put<{ default_locale: Locale }>("/settings/locale", { default_locale: locale })).data.default_locale;
  },
};
