// ============================================================
// SAVANNAZ BABOON - MCP - ABA "MEUS TOKENS"
// ============================================================
//
// - Meus tokens: criar e revogar (MCP:access).
// - Tokens de todas as pessoas: revogar (somente MCP:manage).
//
// Revogar não tem volta, por isso pede confirmação digitada.
// A lista nunca recebe o token completo, só o prefixo.
// ============================================================

import { KeyRound, Plus, RefreshCw, Users } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../context/useInteraction";
import { useMcpTokens } from "../../hooks/baboon/useMcpTokens";
import type { McpTokenAdminSummary, McpTokenSummary } from "../../types/baboon";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import PanelHeader from "../ui/PanelHeader";
import McpTokenCreateDialog from "./McpTokenCreateDialog";
import { formatMcpDate, SCOPE_LABELS, TOKEN_STATUS_LABELS, tokenStatus } from "./mcpFormat";
import { t } from "../../i18n/index.ts";

function TokenRow({
    token,
    owner,
    onRevoke,
}: {
    token: McpTokenSummary;
    owner?: string;
    onRevoke: (token: McpTokenSummary) => void;
}) {
    const status = tokenStatus(token);
    return (
        <li className="mcp-token-row">
            <div className="mcp-token-row__identity">
                <strong>{token.name}</strong>
                <code>{`${token.token_prefix}…`}</code>
                {owner && <span className="mcp-token-row__owner">{owner}</span>}
            </div>
            <dl className="mcp-token-row__facts">
                <div><dt>{t("Escopo")}</dt><dd>{SCOPE_LABELS[token.scope]}</dd></div>
                <div><dt>{t("Vence em")}</dt><dd>{formatMcpDate(token.expires_at)}</dd></div>
                <div><dt>{t("Último uso")}</dt><dd>{token.last_used_at ? formatMcpDate(token.last_used_at) : t("Nunca usado")}</dd></div>
            </dl>
            <div className="mcp-token-row__actions">
                <span className={`mcp-status mcp-status--${status}`}>{TOKEN_STATUS_LABELS[status]}</span>
                {status === "active" && (
                    <Button variant="danger" size="sm" onClick={() => onRevoke(token)}>{t("Revogar")}</Button>
                )}
            </div>
        </li>
    );
}

export default function McpTokensPanel({ canManage }: { canManage: boolean }) {
    const { confirm, notify } = useInteraction();
    const { mine, all, createToken, revokeToken } = useMcpTokens({ canManage });
    const [creating, setCreating] = useState(false);
    const [actionError, setActionError] = useState("");

    const revoke = async (token: McpTokenSummary, asAdmin: boolean) => {
        const owner = asAdmin ? (token as McpTokenAdminSummary).username : null;
        const confirmed = await confirm({
            title: t("Revogar token MCP?"),
            description: owner
                ? t("O token \"{name}\" de {owner} para de funcionar na hora. Quem usa precisará de um token novo.", { name: token.name, owner })
                : t("O token \"{name}\" para de funcionar na hora. O cliente de IA que usa este token perde o acesso.", { name: token.name }),
            detail: t("Não é possível desfazer."),
            confirmLabel: t("Revogar token"),
            tone: "danger",
            requireText: { expected: token.name, label: t("Digite o nome do token para confirmar") },
        });
        if (!confirmed) return;
        setActionError("");
        try {
            await revokeToken(token.id, asAdmin);
            notify({ title: t("Token revogado"), message: t("\"{name}\" não funciona mais.", { name: token.name }), tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível revogar o token.")));
        }
    };

    const myTokens = mine.data ?? [];
    const allTokens = all.data ?? [];

    return (
        <div className="mcp-stack">
            {actionError && (
                <FeedbackBanner tone="error" title={t("Ação não concluída")} message={actionError} onDismiss={() => setActionError("")} />
            )}

            <section className="mcp-panel" aria-labelledby="mcp-my-tokens-title">
                <PanelHeader
                    titleId="mcp-my-tokens-title"
                    title={t("Meus tokens")}
                    description={t("Cada token age com as suas permissões. Validade máxima de 90 dias.")}
                    icon={<KeyRound size={18} strokeWidth={1.8} />}
                    actions={(
                        <>
                            <Button variant="ghost" size="sm" onClick={() => void mine.reload()} busy={mine.loading} loadingLabel={t("Atualizando")}>
                                <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                            </Button>
                            <Button variant="primary" size="sm" onClick={() => setCreating(true)}>
                                <Plus size={15} aria-hidden="true" />{t("Novo token")}
                            </Button>
                        </>
                    )}
                />
                {mine.error && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Lista desatualizada")}
                        message={mine.error}
                        action={{ label: t("Tentar de novo"), onClick: mine.reload, busy: mine.loading }}
                    />
                )}
                {!mine.loading && !mine.error && myTokens.length === 0 ? (
                    <EmptyState
                        compact
                        icon={<KeyRound size={20} strokeWidth={1.8} />}
                        title={t("Nenhum token ainda")}
                        description={t("Crie um token para conectar o Claude, o Codex ou outro cliente de IA.")}
                    />
                ) : (
                    <ul className="mcp-token-list" aria-busy={mine.loading}>
                        {myTokens.map((token) => (
                            <TokenRow key={token.id} token={token} onRevoke={(item) => void revoke(item, false)} />
                        ))}
                    </ul>
                )}
            </section>

            {canManage && (
                <section className="mcp-panel" aria-labelledby="mcp-all-tokens-title">
                    <PanelHeader
                        titleId="mcp-all-tokens-title"
                        title={t("Tokens de todas as pessoas")}
                        description={t("Revogue um token que vazou ou que não deveria existir.")}
                        icon={<Users size={18} strokeWidth={1.8} />}
                        actions={(
                            <Button variant="ghost" size="sm" onClick={() => void all.reload()} busy={all.loading} loadingLabel={t("Atualizando")}>
                                <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                            </Button>
                        )}
                    />
                    {all.error && (
                        <FeedbackBanner
                            tone="error"
                            title={t("Lista desatualizada")}
                            message={all.error}
                            action={{ label: t("Tentar de novo"), onClick: all.reload, busy: all.loading }}
                        />
                    )}
                    {!all.loading && !all.error && allTokens.length === 0 ? (
                        <EmptyState
                            compact
                            icon={<Users size={20} strokeWidth={1.8} />}
                            title={t("Nenhum token criado")}
                            description={t("Quando alguém criar um token MCP, ele aparece aqui.")}
                        />
                    ) : (
                        <ul className="mcp-token-list" aria-busy={all.loading}>
                            {allTokens.map((token) => (
                                <TokenRow
                                    key={token.id}
                                    token={token}
                                    owner={token.username ?? t("Usuário #{user_id}", { user_id: token.user_id })}
                                    onRevoke={(item) => void revoke(item, true)}
                                />
                            ))}
                        </ul>
                    )}
                </section>
            )}

            {creating && <McpTokenCreateDialog onCreate={createToken} onClose={() => setCreating(false)} />}
        </div>
    );
}
