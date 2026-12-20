import { Upload, X } from "lucide-react";
import { createPortal } from "react-dom";
import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { TemplateLibrarySelection } from "../../types/development";
import { Button, IconButton } from "../ui/Button";
import { TextAreaField } from "../ui/TextAreaField";
import { TextField } from "../ui/TextField";
import { FilePicker } from "../ui/FilePicker";
import { TemplateLibrariesSelector } from "./TemplateLibrariesSelector";
import { PRODUCTS } from "../../brand/registry";
import { t } from "../../i18n/index.ts";

interface TemplateEditorDialogProps {
  open: boolean;
  name: string;
  description: string;
  fileKey: number;
  file: File | null;
  libraries: TemplateLibrarySelection[];
  librariesValid: boolean;
  busy: boolean;
  onNameChange: (value: string) => void;
  onDescriptionChange: (value: string) => void;
  onFileChange: (file: File | null) => void;
  onLibrariesChange: (value: TemplateLibrarySelection[]) => void;
  onLibrariesValidationChange: (valid: boolean) => void;
  onSubmit: () => void;
  onClose: () => void;
}

export default function TemplateEditorDialog(props: TemplateEditorDialogProps) {
  const dialogRef = useDialogFocus<HTMLDivElement>({
    open: props.open,
    onClose: props.onClose,
    closeOnEscape: !props.busy,
  });

  if (!props.open) return null;

  return createPortal(
    <div className="templates-editor-backdrop ui-modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !props.busy) props.onClose();
    }}>
      <div
        ref={dialogRef}
        className="templates-editor-dialog ui-modal-surface"
        role="dialog"
        aria-modal="true"
        aria-labelledby="template-editor-title"
        aria-describedby="template-editor-description"
        tabIndex={-1}
      >
        <header className="ui-modal-header templates-editor-dialog__header">
          <div>
            <span className="page-eyebrow">{PRODUCTS.elephant.name}</span>
            <h2 id="template-editor-title">{t("Novo template")}</h2>
            <p id="template-editor-description">{t("Publique uma base versionada e reutilizável para novos projetos.")}</p>
          </div>
          <IconButton label={t("Fechar criação de template")} icon={<X size={18} aria-hidden="true" />} disabled={props.busy} onClick={props.onClose} />
        </header>

        <div className="ui-modal-body templates-editor-dialog__body">
          <div className="templates-form-grid">
            <TextField
              label={t("Nome")}
              value={props.name}
              disabled={props.busy}
              placeholder={t("Ex.: Base de conciliação")}
              autoComplete="off"
              required
              data-autofocus
              onChange={(event) => props.onNameChange(event.target.value)}
            />
            <TextAreaField
              label={t("Descrição")}
              value={props.description}
              disabled={props.busy}
              rows={3}
              placeholder={t("Explique quando este template deve ser utilizado.")}
              containerClassName="templates-field--wide"
              onChange={(event) => props.onDescriptionChange(event.target.value)}
            />
            <FilePicker
              key={props.fileKey}
              label={t("Projeto-base (.zip)")}
              description={t("O ZIP deve representar o projeto completo e conter o arquivo de entrada na raiz lógica.")}
              file={props.file}
              accept=".zip,application/zip"
              disabled={props.busy}
              required
              containerClassName="templates-field--wide"
              onFileChange={props.onFileChange}
            />
          </div>

          <TemplateLibrariesSelector
            value={props.libraries}
            onChange={props.onLibrariesChange}
            onValidationChange={props.onLibrariesValidationChange}
            disabled={props.busy}
            title={t("Bibliotecas da primeira versão")}
            description={t("Opcional. Cada versão selecionada ficará fixada no snapshot v1.")}
          />
        </div>

        <footer className="ui-modal-footer templates-editor-actions">
          <Button variant="ghost" disabled={props.busy} onClick={props.onClose}>{t("Cancelar")}</Button>
          <Button
            variant="primary"
            busy={props.busy}
            loadingLabel={t("Criando template")}
            disabled={!props.name.trim() || !props.file || !props.librariesValid}
            onClick={props.onSubmit}
          >
            <Upload size={16} aria-hidden="true" />
            {t("Criar template")}
          </Button>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
