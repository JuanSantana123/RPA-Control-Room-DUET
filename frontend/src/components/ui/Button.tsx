import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

import { buttonClassName, classes } from "./buttonClasses";
import { t } from "../../i18n/index.ts";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  busy?: boolean;
  fullWidth?: boolean;
  loadingLabel?: string;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "secondary",
    size = "md",
    busy = false,
    fullWidth = false,
    loadingLabel = t("Processando"),
    className,
    disabled,
    type,
    children,
    ...props
  },
  ref,
) {
  return (
    <button
      {...props}
      ref={ref}
      type={type ?? "button"}
      className={buttonClassName({ variant, size, fullWidth, className })}
      aria-busy={busy || undefined}
      aria-label={busy ? loadingLabel : props["aria-label"]}
      disabled={disabled || busy}
      data-loading={busy || undefined}
    >
      <span className="ui-button__content" aria-hidden={busy || undefined}>
        <span className="ui-button__label">{children}</span>
      </span>
      {busy && (
        <>
          <span className="ui-button__spinner" aria-hidden="true" />
          <span className="sr-only">{loadingLabel}</span>
        </>
      )}
    </button>
  );
});

interface IconButtonProps
  extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "aria-label" | "children"> {
  label: string;
  icon: ReactNode;
  variant?: Exclude<ButtonVariant, "primary">;
  size?: Exclude<ButtonSize, "lg">;
  busy?: boolean;
  tooltip?: string;
  loadingLabel?: string;
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  {
    label,
    icon,
    variant = "ghost",
    size = "md",
    busy = false,
    tooltip,
    loadingLabel = t("Processando"),
    className,
    disabled,
    type,
    ...props
  },
  ref,
) {
  return (
    <button
      {...props}
      ref={ref}
      type={type ?? "button"}
      className={classes(
        "ui-button",
        "ui-button--icon",
        `ui-button--${variant}`,
        `ui-button--${size}`,
        className,
      )}
      aria-label={busy ? loadingLabel : label}
      aria-busy={busy || undefined}
      title={tooltip}
      disabled={disabled || busy}
      data-loading={busy || undefined}
    >
      <span className="ui-button__content" aria-hidden="true">
        <span className="ui-button__label">{icon}</span>
      </span>
      {busy && <span className="ui-button__spinner" aria-hidden="true" />}
    </button>
  );
});
