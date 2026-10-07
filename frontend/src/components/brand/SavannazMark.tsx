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
      <svg viewBox="0 0 48 48" role="img" aria-hidden="true" focusable="false">
        <path className="savannaz-mark__horizon" d="M7 14.5C13.8 8.1 23.4 7 32 9.4c3.5 1 6.4 2.6 9 4.8" />
        <path className="savannaz-mark__flow" d="M40.5 12.5c-3.8 6-10.8 7.7-17.2 9.2-7 1.6-13.8 3.7-16.1 10.4 6.7 6.8 17.3 8.8 26.2 5.8 3.1-1 5.7-2.7 7.7-4.8" />
        <path className="savannaz-mark__weave" d="M11.8 35.4c4-6.1 10.8-7.8 17.2-9.3 5.5-1.3 10.8-2.8 13.8-6.8" />
        <circle className="savannaz-mark__node savannaz-mark__node--origin" cx="7" cy="14.5" r="2.5" />
        <circle className="savannaz-mark__node savannaz-mark__node--event" cx="41" cy="33.1" r="2.5" />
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
