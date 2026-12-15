// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - DIÁLOGO DE FORMULÁRIO
// ============================================================
//
// Moldura comum dos cadastros (assistente, fonte, provedor,
// nova versão). Portal em document.body, foco preso e o erro
// fica visível até nova tentativa ou até fechar o diálogo.
// ============================================================

import { Bot, X } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../../hooks/ui/useDialogFocus";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button, IconButton } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";

interface AssistantFormDialogProps {
    idPrefix: string;
    eyebrow: string;
    title: string;
    description: string;
    children: ReactNode;
    submitLabel: string;
    errorTitle: string;
    onSubmit: () => Promise<void>;
    submitDisabled?: boolean;
    wide?: boolean;
    onClose: () => void;
}

export default function AssistantFormDialog({
    idPrefix,
    eyebrow,
    title,
    description,
    children,
    submitLabel,
    errorTitle,
    onSubmit,
    submitDisabled = false,
    wide = false,
    onClose,
}: AssistantFormDialogProps) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const dialogRef = useDialogFocus<HTMLDivElement>({ open: true, onClose, closeOnEscape: !busy });

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (busy || submitDisabled) return;
        setBusy(true);
        setError("");
        try {
            await onSubmit();
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível salvar."));
        } finally {
            setBusy(false);
        }
    };

    return createPortal(
        <div
            className="mcp-dialog-overlay ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget && !busy) onClose();
            }}
        >
            <div
                ref={dialogRef}
                className={`mcp-dialog ui-modal-surface${wide ? " assistant-dialog--wide" : ""}`}
                role="dialog"
                aria-modal="true"
                aria-labelledby={`${idPrefix}-dialog-title`}
                aria-describedby={`${idPrefix}-dialog-description`}
                tabIndex={-1}
            >
                <header className="mcp-dialog__header ui-modal-header">
                    <span className="mcp-dialog__icon" aria-hidden="true">
                        <Bot size={20} strokeWidth={1.8} />
                    </span>
                    <div>
                        <span className="mcp-dialog__eyebrow">{eyebrow}</span>
                        <h2 id={`${idPrefix}-dialog-title`}>{title}</h2>
                        <p id={`${idPrefix}-dialog-description`}>{description}</p>
                    </div>
                    <IconButton
                        className="mcp-dialog__close"
                        label="Fechar"
                        icon={<X size={17} aria-hidden="true" />}
                        disabled={busy}
                        onClick={onClose}
                    />
                </header>
                <form className="mcp-dialog__body" onSubmit={(event) => void submit(event)}>
                    {error && <FeedbackBanner tone="error" title={errorTitle} message={error} onDismiss={() => setError("")} />}
                    {children}
                    <footer className="mcp-dialog__actions ui-modal-footer">
                        <Button variant="ghost" onClick={onClose} disabled={busy}>Cancelar</Button>
                        <Button type="submit" variant="primary" busy={busy} loadingLabel="Salvando" disabled={submitDisabled}>
                            {submitLabel}
                        </Button>
                    </footer>
                </form>
            </div>
        </div>,
        document.body,
    );
}
