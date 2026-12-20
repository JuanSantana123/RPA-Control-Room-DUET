import { LoaderCircle, Search, X } from "lucide-react";
import type { InputHTMLAttributes, KeyboardEvent } from "react";
import { IconButton } from "./Button";
import { TextField } from "./TextField";
import { t } from "../../i18n/index.ts";

interface SearchFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "value" | "onChange"> {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  containerClassName?: string;
  clearLabel?: string;
  loading?: boolean;
}

export default function SearchField({
  label,
  value,
  onValueChange,
  containerClassName,
  clearLabel = t("Limpar pesquisa"),
  loading = false,
  onKeyDown,
  ...props
}: SearchFieldProps) {
  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    onKeyDown?.(event);
    if (!event.defaultPrevented && event.key === "Escape" && value) {
      event.preventDefault();
      onValueChange("");
    }
  };

  return (
    <TextField
      {...props}
      label={label}
      labelHidden
      type="search"
      value={value}
      aria-busy={loading || undefined}
      containerClassName={["ui-search-field", containerClassName].filter(Boolean).join(" ")}
      leadingIcon={<Search size={16} strokeWidth={1.8} />}
      trailingAction={loading ? (
        <LoaderCircle className="ui-search-field__spinner" size={16} aria-hidden="true" />
      ) : value ? (
        <IconButton
          size="sm"
          label={clearLabel}
          icon={<X size={14} aria-hidden="true" />}
          onClick={() => onValueChange("")}
        />
      ) : undefined}
      onKeyDown={handleKeyDown}
      onChange={(event) => onValueChange(event.target.value)}
    />
  );
}
