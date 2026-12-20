// ============================================================
// SAVANNAZ BABOON - MCP - CRIAR TOKEN
// ============================================================
//
// Diálogo em duas etapas:
// 1. formulário (nome, escopo, validade);
// 2. token completo, exibido uma única vez.
//
// O token fica só no estado deste diálogo e some ao fechar.
// Nunca vai para notificações, logs ou console.
// ============================================================

import { Check, Copy, KeyRound, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { McpScope, McpTokenCreate, McpTokenCreated } from "../../types/baboon";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { Button, IconButton } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import PremiumSelect from "../ui/PremiumSelect";
import { TextField } from "../ui/TextField";
import { formatMcpDate, SCOPE_LABELS } from "./mcpFormat";
import { t } from "../../i18n/index.ts";

const EXPIRY_OPTIONS = [7, 30, 60, 90];

interface McpTokenCreateDialogProps {
    onCreate: (payload: McpTokenCreate) => Promise<McpTokenCreated>;
    onClose: () => void;
}

export default function McpTokenCreateDialog({ onCreate, onClose }: McpTokenCreateDialogProps) {
    const [name, setName] = useState("");
    const [scope, setScope] = useState<McpScope>("read");
    const [days, setDays] = useState(30);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [created, setCreated] = useState<McpTokenCreated | null>(null);
    const [copied, setCopied] = useState(false);
    const [copyFailed, setCopyFailed] = useState(false);

    const dialogRef = useDialogFocus<HTMLDivElement>({
        open: true,
        onClose,
        closeOnEscape: !busy && !created,
    });

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (busy || !name.trim()) return;
        setBusy(true);
        setError("");
        try {
            setCreated(await onCreate({ name: name.trim(), scope, expires_in_days: days }));
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível criar o token MCP.")));
        } finally {
            setBusy(false);
        }
    };

    const copy = async () => {
        if (!created) return;
        try {
            await navigator.clipboard.writeText(created.token);
            setCopied(true);
            setCopyFailed(false);
        } catch {
            // Em HTTP pela rede local o navegador bloqueia a área de
            // transferência; o campo abaixo permite copiar à mão.
            setCopyFailed(true);
        }
    };

    return createPortal(
        <div
            className="mcp-dialog-overlay ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget && !busy && !created) onClose();
            }}
        >
            <div
                ref={dialogRef}
                className="mcp-dialog ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby="mcp-token-create-title"
                aria-describedby="mcp-token-create-description"
                tabIndex={-1}
            >
                <header className="mcp-dialog__header ui-modal-header">
                    <span className="mcp-dialog__icon" aria-hidden="true">
                        <KeyRound size={20} strokeWidth={1.8} />
                    </span>
                    <div>
                        <span className="mcp-dialog__eyebrow">{t("Token MCP pessoal")}</span>
                        <h2 id="mcp-token-create-title">{created ? t("Copie seu token agora") : t("Novo token MCP")}</h2>
                        <p id="mcp-token-create-description">
                            {created
                                ? t("Este token aparece só esta vez. Depois de fechar, não é possível vê-lo de novo.")
                                : t("Use este token para conectar um cliente de IA ao Lion com as suas permissões.")}
                        </p>
                    </div>
                    <IconButton
                        className="mcp-dialog__close"
                        label={t("Fechar")}
                        icon={<X size={17} aria-hidden="true" />}
                        disabled={busy}
                        onClick={onClose}
                    />
                </header>

                {created ? (
                    <div className="mcp-dialog__body">
                        <TextField
                            id="mcp-token-value"
                            label={t("Token")}
                            value={created.token}
                            readOnly
                            spellCheck={false}
                            autoComplete="off"
                            className="mcp-token-value"
                            data-autofocus
                            onFocus={(event) => event.currentTarget.select()}
                            trailingAction={(
                                <IconButton
                                    label={copied ? t("Token copiado") : t("Copiar token")}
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
                            <div><dt>{t("Nome")}</dt><dd>{created.name}</dd></div>
                            <div><dt>{t("Escopo")}</dt><dd>{SCOPE_LABELS[created.scope]}</dd></div>
                            <div><dt>{t("Vence em")}</dt><dd>{formatMcpDate(created.expires_at)}</dd></div>
                        </dl>
                        <FeedbackBanner
                            tone="info"
                            title={t("Guarde em local seguro")}
                            message={t("Quem tiver este token age no Lion com as suas permissões, dentro do escopo escolhido. Se ele vazar, revogue na lista de tokens.")}
                        />
                        <footer className="mcp-dialog__actions ui-modal-footer">
                            <Button variant="primary" onClick={onClose}>{t("Já copiei, fechar")}</Button>
                        </footer>
                    </div>
                ) : (
                    <form className="mcp-dialog__body" onSubmit={(event) => void submit(event)}>
                        {error && <FeedbackBanner tone="error" title={t("Token não criado")} message={error} onDismiss={() => setError("")} />}
                        <TextField
                            id="mcp-token-name"
                            label={t("Nome do token")}
                            description={t("Ajuda a reconhecer onde ele é usado. Ex.: Claude Desktop do notebook.")}
                            value={name}
                            maxLength={80}
                            required
                            disabled={busy}
                            autoComplete="off"
                            data-autofocus
                            onChange={(event) => setName(event.target.value)}
                        />
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor="mcp-token-scope">{t("Escopo")}</label>
                            <PremiumSelect
                                id="mcp-token-scope"
                                value={scope}
                                disabled={busy}
                                onChange={(event) => setScope(event.target.value as McpScope)}
                            >
                                <option value="read">{SCOPE_LABELS.read}</option>
                                <option value="read_execute">{SCOPE_LABELS.read_execute}</option>
                            </PremiumSelect>
                            <span className="ui-field__description">
                                {t("Leitura e execução permite iniciar robôs, se a ferramenta estiver ligada e seu perfil permitir.")}
                            </span>
                        </div>
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor="mcp-token-days">{t("Validade")}</label>
                            <PremiumSelect
                                id="mcp-token-days"
                                value={String(days)}
                                disabled={busy}
                                onChange={(event) => setDays(Number(event.target.value))}
                            >
                                {EXPIRY_OPTIONS.map((option) => (
                                    <option key={option} value={option}>{t("{option} dias", { option })}</option>
                                ))}
                            </PremiumSelect>
                        </div>
                        <footer className="mcp-dialog__actions ui-modal-footer">
                            <Button variant="ghost" onClick={onClose} disabled={busy}>{t("Cancelar")}</Button>
                            <Button type="submit" variant="primary" busy={busy} loadingLabel={t("Criando token")} disabled={!name.trim()}>
                                {t("Criar token")}
                            </Button>
                        </footer>
                    </form>
                )}
            </div>
        </div>,
        document.body,
    );
}
