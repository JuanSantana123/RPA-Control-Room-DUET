import { MonitorCog, Moon, Sun } from "lucide-react";
import { useTheme, type ThemePreference } from "../../context/theme";
import { t } from "../../i18n/index.ts";

const options: Array<{
  value: ThemePreference;
  label: string;
  shortLabel: string;
  icon: typeof Sun;
}> = [
  { value: "light", get label() { return t("Usar tema claro"); }, get shortLabel() { return t("Claro"); }, icon: Sun },
  { value: "dark", get label() { return t("Usar tema escuro"); }, get shortLabel() { return t("Escuro"); }, icon: Moon },
  { value: "system", get label() { return t("Seguir tema do sistema"); }, get shortLabel() { return t("Sistema"); }, icon: MonitorCog },
];

export function ThemeSwitcher({ variant = "compact" }: { variant?: "compact" | "labeled" }) {
  const { preference, setPreference } = useTheme();

  return (
    <div className={`theme-switcher theme-switcher--${variant}`} role="group" aria-label={t("Tema da interface")}>
      {options.map(({ value, label, shortLabel, icon: Icon }) => (
        <button
          key={value}
          type="button"
          className="theme-switcher__option"
          aria-label={label}
          aria-pressed={preference === value}
          title={label}
          onClick={() => setPreference(value)}
        >
          <Icon size={16} strokeWidth={1.9} aria-hidden="true" />
          <span className="theme-switcher__label">{shortLabel}</span>
        </button>
      ))}
    </div>
  );
}
