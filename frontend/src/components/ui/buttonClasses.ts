import type { ButtonSize, ButtonVariant } from "./Button";

// Classes do Button. Também para link com aparência de botão
// (ex.: abrir um site citado).
export function classes(...values: Array<string | false | undefined>) {
  return values.filter(Boolean).join(" ");
}

export function buttonClassName({
  variant = "secondary",
  size = "md",
  fullWidth = false,
  className,
}: {
  variant?: ButtonVariant;
  size?: ButtonSize;
  fullWidth?: boolean;
  className?: string;
} = {}) {
  return classes(
    "ui-button",
    `ui-button--${variant}`,
    `ui-button--${size}`,
    fullWidth && "ui-button--full",
    className,
  );
}
