import { MonitorCog, Moon, Sun } from "lucide-react";
import { useTheme, type ThemePreference } from "../../context/theme";

const options: Array<{
  value: ThemePreference;
  label: string;
  shortLabel: string;
  icon: typeof Sun;
}> = [
  { value: "light", label: "Usar tema claro", shortLabel: "Claro", icon: Sun },
  { value: "dark", label: "Usar tema escuro", shortLabel: "Escuro", icon: Moon },
  { value: "system", label: "Seguir tema do sistema", shortLabel: "Sistema", icon: MonitorCog },
];

export function ThemeSwitcher({ variant = "compact" }: { variant?: "compact" | "labeled" }) {
  const { preference, setPreference } = useTheme();

  return (
    <div className={`theme-switcher theme-switcher--${variant}`} role="group" aria-label="Tema da interface">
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
