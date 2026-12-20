import { useSyncExternalStore } from "react";
import { currentLocale, subscribeLocale, type Locale } from "./index.ts";

/** Idioma atual. Quem guarda texto em useMemo depende deste valor. */
export function useLocale(): Locale {
  return useSyncExternalStore(subscribeLocale, currentLocale);
}
