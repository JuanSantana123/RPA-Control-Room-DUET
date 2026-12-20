// ============================================================
// SAVANNAZ CORE - USERS - SENHA INICIAL
// ============================================================
//
// Três situações no mesmo diálogo:
// - escolher como entregar outra senha (reenviar ou mostrar);
// - avisar que o e-mail não saiu e oferecer as mesmas opções;
// - mostrar a senha uma única vez.
//
// A senha nunca vai para notificações, logs ou console.
// ============================================================

import { Check, Copy, KeyRound, X } from "lucide-react";
import { useState } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { InitialPasswordTarget } from "../../hooks/users/useInitialPassword";
import type { InitialPasswordResult } from "../../types/users";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { Button, IconButton } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import { TextField } from "../ui/TextField";
import { t } from "../../i18n/index.ts";

interface InitialPasswordDialogProps {
    target: InitialPasswordTarget;
    result: InitialPasswordResult | null;
    emailReady: boolean | null;
    onIssue: (delivery: "email" | "show") => Promise<void>;
    onClose: () => void;
}

export default function InitialPasswordDialog({ target, result, emailReady, onIssue, onClose }: InitialPasswordDialogProps) {
    const [busy, setBusy] = useState<"email" | "show" | null>(null);
    const [error, setError] = useState("");
    const [copied, setCopied] = useState(false);
    const [copyFailed, setCopyFailed] = useState(false);

    const shown = result?.delivery === "shown" ? result : null;
    const canEmail = Boolean(target.email) && emailReady !== false;

    const dialogRef = useDialogFocus<HTMLDivElement>({
        open: true,
        onClose,
        closeOnEscape: !busy && !shown,
    });

    const issue = async (delivery: "email" | "show") => {
        if (busy) return;
        setBusy(delivery);
        setError("");
        try {
            await onIssue(delivery);
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível criar outra senha inicial.")));
        } finally {
            setBusy(null);
        }
    };

    const copy = async () => {
        if (!shown) return;
        try {
            await navigator.clipboard.writeText(shown.password);
            setCopied(true);
            setCopyFailed(false);
        } catch {
            // Em HTTP pela rede local o navegador bloqueia a área de
            // transferência; o campo permite copiar à mão.
            setCopyFailed(true);
        }
    };

    return createPortal(
        <div
            className="mcp-dialog-overlay ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget && !busy && !shown) onClose();
            }}
        >
            <div
                ref={dialogRef}
                className="mcp-dialog ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby="initial-password-title"
                aria-describedby="initial-password-description"
                tabIndex={-1}
            >
                <header className="mcp-dialog__header ui-modal-header">
                    <span className="mcp-dialog__icon" aria-hidden="true">
                        <KeyRound size={20} strokeWidth={1.8} />
                    </span>
                    <div>
                        <span className="mcp-dialog__eyebrow">{t("Primeiro acesso")}</span>
                        <h2 id="initial-password-title">
                            {shown ? t("Copie a senha inicial agora") : t("Reenviar senha inicial")}
                        </h2>
                        <p id="initial-password-description">
                            {shown
                                ? t("Ela aparece só esta vez. Entregue para {name} por um canal seguro.", { name: target.name })
                                : t("O SAVANNAZ cria outra senha para {name}. A anterior deixa de valer.", { name: target.name })}
                        </p>
                    </div>
                    <IconButton
                        className="mcp-dialog__close"
                        label={t("Fechar")}
                        icon={<X size={17} aria-hidden="true" />}
                        disabled={busy !== null}
                        onClick={onClose}
                    />
                </header>

                <div className="mcp-dialog__body">
                    {error && <FeedbackBanner tone="error" title={t("Senha não criada")} message={error} onDismiss={() => setError("")} />}
                    {result?.delivery === "email_failed" && (
                        <FeedbackBanner
                            tone="warning"
                            title={t("O e-mail não saiu")}
                            message={t("O usuário está criado, mas a senha não foi enviada para {email}. Envie de novo ou mostre a senha na tela.", { email: result.email_hint })}
                        />
                    )}

                    {shown ? (
                        <>
                            <TextField
                                id="initial-password-value"
                                label={t("Senha inicial")}
                                value={shown.password}
                                readOnly
                                spellCheck={false}
                                autoComplete="off"
                                className="mcp-token-value"
                                data-autofocus
                                onFocus={(event) => event.currentTarget.select()}
                                trailingAction={(
                                    <IconButton
                                        label={copied ? t("Senha copiada") : t("Copiar senha")}
                                        icon={copied ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
                                        onClick={() => void copy()}
                                    />
                                )}
                            />
                            {copyFailed && (
                                <FeedbackBanner
                                    tone="warning"
                                    title={t("Não foi possível copiar automaticamente")}
                                    message={t("Selecione o texto do campo e copie com Ctrl+C.")}
                                />
                            )}
                            <dl className="mcp-token-facts">
                                <div><dt>{t("Nome de usuário")}</dt><dd>{target.username}</dd></div>
                                <div><dt>{t("Validade")}</dt><dd>{t("{count} minutos", { count: shown.expires_in_minutes })}</dd></div>
                            </dl>
                            <FeedbackBanner
                                tone="info"
                                title={t("A pessoa cria a própria senha")}
                                message={t("Isso acontece no primeiro acesso. Se o prazo passar, gere outra senha na lista de usuários.")}
                            />
                            <footer className="mcp-dialog__actions ui-modal-footer">
                                <Button variant="primary" onClick={onClose}>{t("Já copiei, fechar")}</Button>
                            </footer>
                        </>
                    ) : (
                        <>
                            {!canEmail && (
                                <FeedbackBanner
                                    tone="info"
                                    title={t("Envio por e-mail indisponível")}
                                    message={target.email
                                        ? t("Configure e teste o envio em Administração > Configurações. Enquanto isso, mostre a senha na tela.")
                                        : t("Este usuário não tem e-mail. Mostre a senha na tela ou cadastre o e-mail em Forma de acesso.")}
                                />
                            )}
                            <dl className="mcp-token-facts">
                                <div><dt>{t("Nome de usuário")}</dt><dd>{target.username}</dd></div>
                                {target.email && <div><dt>{t("E-mail")}</dt><dd>{target.email}</dd></div>}
                                <div><dt>{t("Validade")}</dt><dd>{t("{count} minutos", { count: 15 })}</dd></div>
                            </dl>
                            <footer className="mcp-dialog__actions ui-modal-footer">
                                <Button
                                    variant={canEmail ? "secondary" : "primary"}
                                    disabled={busy !== null}
                                    onClick={() => void issue("show")}
                                >
                                    {t("Mostrar na tela")}
                                </Button>
                                {canEmail && (
                                    <Button variant="primary" disabled={busy !== null} data-autofocus onClick={() => void issue("email")}>
                                        {busy === "email" ? t("Enviando...") : t("Enviar por e-mail")}
                                    </Button>
                                )}
                            </footer>
                        </>
                    )}
                </div>
            </div>
        </div>,
        document.body,
    );
}
