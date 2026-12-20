// ============================================================
// SAVANNAZ BABOON - MCP - ABA "FERRAMENTAS"
// ============================================================
//
// Somente MCP:manage.
//
// - Configuração geral: interruptor do MCP e limites.
// - Ferramentas: ligar/desligar e escolher os perfis de acesso.
//
// Tudo começa desligado. Toda mudança pede motivo e vai para a
// auditoria. Ligar o MCP mostra um aviso e muda o botão para
// "Ligar MCP e salvar".
// ============================================================

import { Power, RefreshCw, ShieldCheck, Wrench } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../context/useInteraction";
import { useMcpTools } from "../../hooks/baboon/useMcpTools";
import type { McpGeneralSettings, McpRoleOption, McpToolState } from "../../types/baboon";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import PanelHeader from "../ui/PanelHeader";
import { Switch } from "../ui/Switch";
import { TextField } from "../ui/TextField";
import McpChangeDialog from "./McpChangeDialog";
import { formatMcpDate, RISK_LABELS } from "./mcpFormat";
import { t } from "../../i18n/index.ts";
import { serverText } from "../../i18n/server.ts";
import { permissionLabel } from "../../utils/permissionLabels.ts";

function SettingsDialog({
    current,
    onSave,
    onClose,
}: {
    current: McpGeneralSettings;
    onSave: (next: Omit<McpGeneralSettings, "updated_at" | "updated_by_user_id" | "update_reason">, reason: string) => Promise<void>;
    onClose: () => void;
}) {
    const [enabled, setEnabled] = useState(current.enabled);
    const [callsPerMinute, setCallsPerMinute] = useState(String(current.calls_per_minute));
    const [executionsPerHour, setExecutionsPerHour] = useState(String(current.executions_per_hour));
    const calls = Number(callsPerMinute);
    const executions = Number(executionsPerHour);
    const callsError = Number.isInteger(calls) && calls >= 1 && calls <= 600 ? "" : t("Use um número de 1 a 600.");
    const executionsError = Number.isInteger(executions) && executions >= 1 && executions <= 500 ? "" : t("Use um número de 1 a 500.");
    const turningOn = enabled && !current.enabled;

    return (
        <McpChangeDialog
            idPrefix="mcp-settings"
            eyebrow={t("Configuração geral")}
            title={t("Alterar o MCP")}
            description={t("O interruptor geral desliga todas as ferramentas de uma vez, sem perder a escolha de cada uma.")}
            submitLabel={turningOn ? t("Ligar MCP e salvar") : t("Salvar configuração")}
            onClose={onClose}
            submitDisabled={Boolean(callsError || executionsError)}
            onSubmit={async (reason) => {
                await onSave({ enabled, calls_per_minute: calls, executions_per_hour: executions }, reason);
            }}
        >
            <Switch
                label={t("MCP ligado")}
                description={t("Desligado, nenhum cliente de IA consegue usar ferramentas.")}
                checked={enabled}
                onChange={(event) => setEnabled(event.target.checked)}
            />
            {turningOn && (
                <FeedbackBanner
                    tone="warning"
                    title={t("Você vai ligar o MCP")}
                    message={t("Clientes de IA com token válido poderão usar as ferramentas ligadas, conforme o perfil de cada pessoa.")}
                />
            )}
            <div className="mcp-form-grid">
                <TextField
                    id="mcp-settings-calls"
                    label={t("Chamadas por minuto")}
                    description={t("Limite por pessoa.")}
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={600}
                    value={callsPerMinute}
                    error={callsError}
                    onChange={(event) => setCallsPerMinute(event.target.value)}
                />
                <TextField
                    id="mcp-settings-executions"
                    label={t("Execuções por hora")}
                    description={t("Limite por pessoa.")}
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={500}
                    value={executionsPerHour}
                    error={executionsError}
                    onChange={(event) => setExecutionsPerHour(event.target.value)}
                />
            </div>
        </McpChangeDialog>
    );
}

function ToolDialog({
    tool,
    roles,
    onSave,
    onClose,
}: {
    tool: McpToolState;
    roles: McpRoleOption[];
    onSave: (enabled: boolean, roleIds: number[], reason: string) => Promise<void>;
    onClose: () => void;
}) {
    const [enabled, setEnabled] = useState(tool.enabled);
    const [roleIds, setRoleIds] = useState<number[]>(tool.role_ids);
    const toggleRole = (roleId: number, checked: boolean) => {
        setRoleIds((current) => (checked ? [...current, roleId] : current.filter((id) => id !== roleId)));
    };

    return (
        <McpChangeDialog
            idPrefix="mcp-tool"
            eyebrow={t("Ferramenta · {RISK_LABELS}", { RISK_LABELS: RISK_LABELS[tool.risk] })}
            title={serverText(tool.title)}
            description={serverText(tool.description)}
            submitLabel={t("Salvar ferramenta")}
            onClose={onClose}
            onSubmit={(reason) => onSave(enabled, roleIds, reason)}
        >
            <Switch
                label={t("Ferramenta ligada")}
                description={t("Só funciona com o MCP ligado e para os perfis marcados abaixo.")}
                checked={enabled}
                onChange={(event) => setEnabled(event.target.checked)}
            />
            <fieldset className="mcp-role-picker">
                <legend>{t("Perfis que podem usar")}</legend>
                <p className="mcp-role-picker__hint">
                    {t("A pessoa também precisa de: {required_permissions}.", { required_permissions: tool.required_permissions.map(permissionLabel).join(", ") })}
                </p>
                {roles.length === 0 ? (
                    <p className="mcp-role-picker__hint">{t("Nenhum perfil de acesso cadastrado.")}</p>
                ) : (
                    <div className="mcp-role-picker__options">
                        {roles.map((role) => (
                            <label key={role.id} className="mcp-role-option">
                                <input
                                    type="checkbox"
                                    checked={roleIds.includes(role.id)}
                                    onChange={(event) => toggleRole(role.id, event.target.checked)}
                                />
                                <span>{role.name}</span>
                            </label>
                        ))}
                    </div>
                )}
                {enabled && roleIds.length === 0 && (
                    <p className="mcp-role-picker__warning" role="status">
                        {t("Ligada sem perfis, ninguém consegue usar esta ferramenta.")}
                    </p>
                )}
            </fieldset>
        </McpChangeDialog>
    );
}

export default function McpToolsPanel() {
    const { notify } = useInteraction();
    const { settings, tools, roles, updateSettings, updateTool } = useMcpTools({ enabled: true });
    const [editingSettings, setEditingSettings] = useState(false);
    const [editingTool, setEditingTool] = useState<McpToolState | null>(null);

    const roleNames = new Map((roles.data ?? []).map((role) => [role.id, role.name]));
    const current = settings.data;
    const toolList = tools.data ?? [];

    return (
        <div className="mcp-stack">
            <section className="mcp-panel" aria-labelledby="mcp-settings-title">
                <PanelHeader
                    titleId="mcp-settings-title"
                    title={t("Configuração geral")}
                    description={t("Interruptor do MCP e limites de uso por pessoa.")}
                    icon={<Power size={18} strokeWidth={1.8} />}
                    actions={(
                        <Button variant="secondary" size="sm" disabled={!current} onClick={() => setEditingSettings(true)}>
                            {t("Alterar")}
                        </Button>
                    )}
                />
                {settings.error && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Configuração desatualizada")}
                        message={settings.error}
                        action={{ label: t("Tentar de novo"), onClick: settings.reload, busy: settings.loading }}
                    />
                )}
                {current && (
                    <dl className="mcp-settings-facts">
                        <div>
                            <dt>{t("MCP")}</dt>
                            <dd><span className={`mcp-status mcp-status--${current.enabled ? "active" : "off"}`}>{current.enabled ? t("Ligado") : t("Desligado")}</span></dd>
                        </div>
                        <div><dt>{t("Chamadas por minuto")}</dt><dd>{current.calls_per_minute}</dd></div>
                        <div><dt>{t("Execuções por hora")}</dt><dd>{current.executions_per_hour}</dd></div>
                        <div><dt>{t("Última mudança")}</dt><dd>{current.updated_at ? formatMcpDate(current.updated_at) : t("Nunca alterado")}</dd></div>
                    </dl>
                )}
            </section>

            <section className="mcp-panel" aria-labelledby="mcp-tools-title">
                <PanelHeader
                    titleId="mcp-tools-title"
                    title={t("Ferramentas")}
                    description={t("O que um cliente de IA pode fazer no Lion. Ligue só o necessário.")}
                    icon={<Wrench size={18} strokeWidth={1.8} />}
                    actions={(
                        <Button
                            variant="ghost"
                            size="sm"
                            busy={tools.loading || roles.loading}
                            loadingLabel={t("Atualizando")}
                            onClick={() => { void tools.reload(); void roles.reload(); }}
                        >
                            <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                        </Button>
                    )}
                />
                {(tools.error || roles.error) && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Ferramentas desatualizadas")}
                        message={tools.error || roles.error}
                        action={{ label: t("Tentar de novo"), onClick: async () => { await Promise.all([tools.reload(), roles.reload()]); } }}
                    />
                )}
                {!tools.loading && !tools.error && toolList.length === 0 ? (
                    <EmptyState compact icon={<Wrench size={20} strokeWidth={1.8} />} title={t("Nenhuma ferramenta")} description={t("O catálogo de ferramentas está vazio.")} />
                ) : (
                    <ul className="mcp-tool-list" aria-busy={tools.loading}>
                        {toolList.map((tool) => (
                            <li key={tool.name} className="mcp-tool-row">
                                <div className="mcp-tool-row__identity">
                                    <strong>{serverText(tool.title)}</strong>
                                    <code>{tool.name}</code>
                                    <p>{serverText(tool.description)}</p>
                                </div>
                                <div className="mcp-tool-row__meta">
                                    <span className={`mcp-risk mcp-risk--${tool.risk}`}>{RISK_LABELS[tool.risk]}</span>
                                    <span className="mcp-tool-row__roles">
                                        <ShieldCheck size={14} aria-hidden="true" />
                                        {tool.role_ids.length
                                            ? tool.role_ids.map((id) => roleNames.get(id) ?? t("Perfil #{id}", { id })).join(", ")
                                            : t("Nenhum perfil")}
                                    </span>
                                </div>
                                <div className="mcp-tool-row__actions">
                                    <span className={`mcp-status mcp-status--${tool.enabled ? "active" : "off"}`}>{tool.enabled ? t("Ligada") : t("Desligada")}</span>
                                    <Button variant="secondary" size="sm" disabled={!roles.data} onClick={() => setEditingTool(tool)}>
                                        {t("Alterar")}
                                    </Button>
                                </div>
                            </li>
                        ))}
                    </ul>
                )}
            </section>

            {editingSettings && current && (
                <SettingsDialog
                    current={current}
                    onClose={() => setEditingSettings(false)}
                    onSave={async (next, reason) => {
                        await updateSettings({ ...next, reason });
                        setEditingSettings(false);
                        notify({ title: t("Configuração do MCP salva"), tone: "success" });
                    }}
                />
            )}

            {editingTool && roles.data && (
                <ToolDialog
                    tool={editingTool}
                    roles={roles.data}
                    onClose={() => setEditingTool(null)}
                    onSave={async (enabled, roleIds, reason) => {
                        await updateTool(editingTool.name, { enabled, role_ids: roleIds, reason });
                        setEditingTool(null);
                        notify({ title: t("Ferramenta salva"), message: editingTool.title, tone: "success" });
                    }}
                />
            )}
        </div>
    );
}
