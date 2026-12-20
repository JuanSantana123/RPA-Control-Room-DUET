import { t } from "../../i18n/index.ts";
export type SavannazMarkTone = "auto" | "light" | "dark" | "monochrome";

export interface SavannazMarkProps {
  compact?: boolean;
  tone?: SavannazMarkTone;
  className?: string;
}

export function SavannazMark({ compact = false, tone = "auto", className = "" }: SavannazMarkProps) {
  const classes = [
    "brand-mark",
    "savannaz-mark",
    compact ? "brand-mark--compact" : "",
    `savannaz-mark--${tone}`,
    className,
  ].filter(Boolean).join(" ");

  return (
    <span className={classes} aria-label="SAVANNAZ" data-brand-family="savannaz-official">
      <img className="savannaz-mark__image" src="/brand/products/savannaz-mark.png" alt="" aria-hidden="true" draggable="false" />
      {!compact && (
        <span className="brand-wordmark savannaz-wordmark">
          <strong>SAVANNAZ</strong>
          <small>{t("Ecossistema de automação")}</small>
        </span>
      )}
    </span>
  );
}
