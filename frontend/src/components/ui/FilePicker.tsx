import { FileArchive, FolderOpen } from "lucide-react";
import { useId, useRef, type InputHTMLAttributes, type ReactNode } from "react";
import { Button } from "./Button";
import { t } from "../../i18n/index.ts";

export interface FilePickerProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "children" | "onChange" | "type" | "value"> {
  label: ReactNode;
  description?: ReactNode;
  file: File | null;
  onFileChange: (file: File | null) => void;
  buttonLabel?: string;
  emptyLabel?: string;
  error?: string;
  containerClassName?: string;
}

function classes(...values: Array<string | false | undefined>) {
  return values.filter(Boolean).join(" ");
}

export function FilePicker({
  id,
  label,
  description,
  file,
  onFileChange,
  buttonLabel = t("Escolher arquivo"),
  emptyLabel = t("Nenhum arquivo selecionado"),
  error,
  containerClassName,
  disabled,
  required,
  ...inputProps
}: FilePickerProps) {
  const generatedId = useId();
  const inputId = id ?? `file-picker-${generatedId.replace(/:/g, "")}`;
  const descriptionId = description ? `${inputId}-description` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div className={classes("ui-file-picker ui-field", containerClassName)} data-selected={file ? "true" : undefined}>
      <div className="ui-file-picker__heading">
        <label className="ui-field__label" htmlFor={inputId}>{label}</label>
        {required && <span className="ui-file-picker__required">{t("Obrigatório")}</span>}
      </div>
      <div className={classes("ui-file-picker__surface", error && "ui-file-picker__surface--error")}>
        <span className="ui-file-picker__file-icon" aria-hidden="true"><FileArchive size={18} /></span>
        <span className="ui-file-picker__filename" title={file?.name ?? emptyLabel}>
          {file?.name ?? emptyLabel}
        </span>
        <Button
          variant="secondary"
          size="sm"
          disabled={disabled}
          onClick={() => inputRef.current?.click()}
        >
          <FolderOpen size={15} aria-hidden="true" />
          {buttonLabel}
        </Button>
        <input
          {...inputProps}
          ref={inputRef}
          id={inputId}
          className="sr-only"
          type="file"
          disabled={disabled}
          required={required}
          aria-invalid={error ? "true" : undefined}
          aria-describedby={[descriptionId, errorId].filter(Boolean).join(" ") || undefined}
          aria-errormessage={errorId}
          onChange={(event) => onFileChange(event.target.files?.[0] ?? null)}
        />
      </div>
      {description && <small id={descriptionId} className="ui-field__description">{description}</small>}
      {error && <small id={errorId} className="ui-field__error" role="alert">{error}</small>}
    </div>
  );
}
