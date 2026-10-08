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
    <span className={classes} aria-label="SAVANNAZ">
      <svg viewBox="0 0 48 48" role="img" aria-hidden="true" focusable="false" data-brand-geometry="horizon-circuit-v2">
        <path className="savannaz-mark__circuit" d="M39 10C32 6 22 6 15 10 8 14 8 20 14 23c5 3 14-1 21 3 7 4 5 11-2 14-8 4-18 1-24-3" />
        <path className="savannaz-mark__signal" d="M9 11c7 6 15 7 24 3M15 35c8-5 17-4 25 2" />
        <path className="savannaz-mark__gateway" d="m24 20 4 4-4 4-4-4 4-4Z" />
        <circle className="savannaz-mark__node savannaz-mark__node--origin" cx="39" cy="10" r="2.4" />
        <circle className="savannaz-mark__node savannaz-mark__node--event" cx="9" cy="37" r="2.4" />
      </svg>
      {!compact && (
        <span className="brand-wordmark savannaz-wordmark">
          <strong>SAVANNAZ</strong>
          <small>Automation ecosystem</small>
        </span>
      )}
    </span>
  );
}
