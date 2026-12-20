// ============================================================
// SAVANNAZ BABOON - MCP - DIÁLOGO DE MUDANÇA COM MOTIVO
// ============================================================
//
// Moldura comum para alterar a configuração geral ou uma
// ferramenta. O motivo é obrigatório (3 a 500 caracteres) e vai
// para a auditoria. O erro fica visível até nova tentativa ou
// até fechar o diálogo.
// ============================================================

import { Settings2, X } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { Button, IconButton } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import { TextAreaField } from "../ui/TextAreaField";
import { t } from "../../i18n/index.ts";

interface McpChangeDialogProps {
    idPrefix: string;
    eyebrow: string;
    title: string;
    description: string;
    children: ReactNode;
    submitLabel: string;
    onSubmit: (reason: string) => Promise<void>;
    /** Bloqueia o envio enquanto os campos do próprio diálogo estão inválidos. */
    submitDisabled?: boolean;
    onClose: () => void;
}

export default function McpChangeDialog({
    idPrefix,
    eyebrow,
    title,
    description,
    children,
    submitLabel,
    onSubmit,
    submitDisabled = false,
    onClose,
}: McpChangeDialogProps) {
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const dialogRef = useDialogFocus<HTMLDivElement>({ open: true, onClose, closeOnEscape: !busy });
    const reasonOk = reason.trim().length >= 3;

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (busy || !reasonOk || submitDisabled) return;
        setBusy(true);
        setError("");
        try {
            await onSubmit(reason.trim());
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível salvar a mudança.")));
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
                className="mcp-dialog ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby={`${idPrefix}-title`}
                aria-describedby={`${idPrefix}-description`}
                tabIndex={-1}
            >
                <header className="mcp-dialog__header ui-modal-header">
                    <span className="mcp-dialog__icon" aria-hidden="true">
                        <Settings2 size={20} strokeWidth={1.8} />
                    </span>
                    <div>
                        <span className="mcp-dialog__eyebrow">{eyebrow}</span>
                        <h2 id={`${idPrefix}-title`}>{title}</h2>
                        <p id={`${idPrefix}-description`}>{description}</p>
                    </div>
                    <IconButton
                        className="mcp-dialog__close"
                        label={t("Fechar")}
                        icon={<X size={17} aria-hidden="true" />}
                        disabled={busy}
                        onClick={onClose}
                    />
                </header>
                <form className="mcp-dialog__body" onSubmit={(event) => void submit(event)}>
                    {error && <FeedbackBanner tone="error" title={t("Mudança não salva")} message={error} onDismiss={() => setError("")} />}
                    {children}
                    <TextAreaField
                        id={`${idPrefix}-reason`}
                        label={t("Motivo da mudança")}
                        description={t("Obrigatório. Fica registrado na auditoria.")}
                        value={reason}
                        maxLength={500}
                        rows={3}
                        required
                        disabled={busy}
                        onChange={(event) => setReason(event.target.value)}
                    />
                    <footer className="mcp-dialog__actions ui-modal-footer">
                        <Button variant="ghost" onClick={onClose} disabled={busy}>{t("Cancelar")}</Button>
                        <Button type="submit" variant="primary" busy={busy} loadingLabel={t("Salvando")} disabled={!reasonOk || submitDisabled}>
                            {submitLabel}
                        </Button>
                    </footer>
                </form>
            </div>
        </div>,
        document.body,
    );
}
