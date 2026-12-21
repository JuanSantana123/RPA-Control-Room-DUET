// ============================================================
// SAVANNAZ - IA > USO E CUSTOS > ORÇAMENTOS
// ============================================================
//
// Limite de tokens ou de dinheiro por dia ou por mês, para um
// agente, uma pasta (com as subpastas) ou a empresa toda.
// Sem orçamento, nada é limitado. O limite é conferido antes de
// cada pergunta; a que já começou termina.
// ============================================================

import { Pencil, Plus, Trash2, Wallet } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { t } from "../../../i18n/index.ts";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AIBudgetItem, AIBudgetSave, AIBudgetTargets } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatCost, formatTokens } from "./aiUsageFormat";

function targetText(budget: AIBudgetItem): string {
    if (budget.scope === "global") return t("Empresa toda");
    if (budget.scope === "folder") return t("Pasta: {name}", { name: budget.target_name ?? "—" });
    return t("Agente: {name}", { name: budget.target_name ?? "—" });
}

function amountText(value: string, budget: AIBudgetItem): string {
    if (budget.unit === "money") return formatCost(value, budget.currency ?? "");
    return t("{n} tokens", { n: formatTokens(Number(value)) });
}

function periodText(period: AIBudgetItem["period"]): string {
    return period === "day" ? t("Por dia") : t("Por mês");
}

function BudgetStatus({ budget }: { budget: AIBudgetItem }) {
    if (!budget.reached) return <span className="mcp-status mcp-status--active">{t("Dentro do limite")}</span>;
    return budget.action === "block"
        ? <span className="mcp-status mcp-status--revoked">{t("Bloqueando")}</span>
        : <span className="mcp-status mcp-status--warning">{t("Limite atingido")}</span>;
}

interface Props {
    canManage: boolean;
}

export default function AssistantBudgetsPanel({ canManage }: Props) {
    const { confirm, notify } = useInteraction();
    const budgets = useMcpResource(baboonAssistantsApi.listAiBudgets, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os orçamentos."),
    });
    const targets = useMcpResource(baboonAssistantsApi.listAiBudgetTargets, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar os agentes e as pastas."),
    });
    const [editing, setEditing] = useState<AIBudgetItem | "new" | null>(null);
    const [removeError, setRemoveError] = useState("");
    const list = budgets.data ?? [];

    async function remove(budget: AIBudgetItem) {
        const accepted = await confirm({
            title: t("Excluir orçamento?"),
            description: t("O limite deixa de valer na próxima pergunta. O uso já gravado não muda."),
            detail: targetText(budget),
            confirmLabel: t("Excluir orçamento"),
            tone: "danger",
        });
        if (!accepted) return;
        setRemoveError("");
        try {
            await baboonAssistantsApi.deleteAiBudget(budget.id);
            await budgets.reload();
            notify({ title: t("Orçamento excluído"), message: targetText(budget), tone: "success" });
        } catch (error) {
            setRemoveError(getApiErrorMessage(error, t("Não foi possível excluir o orçamento.")));
        }
    }

    const newButton = canManage ? (
        <Button variant="primary" size="sm" onClick={() => setEditing("new")}>
            <Plus size={15} aria-hidden="true" />{t("Novo orçamento")}
        </Button>
    ) : undefined;

    return (
        <section className="agent-page-section ai-usage" aria-label={t("Orçamentos de IA")}>
            <PanelHeader
                icon={<Wallet size={18} aria-hidden="true" />}
                title={t("Orçamentos de IA")}
                description={t("O limite é conferido antes de cada pergunta. A que já começou termina, então o gasto pode passar um pouco do limite.")}
                actions={newButton}
            />
            {budgets.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Orçamentos desatualizados")}
                    message={budgets.error}
                    action={{ label: t("Tentar de novo"), onClick: budgets.reload, busy: budgets.loading }}
                />
            )}
            {removeError && (
                <FeedbackBanner tone="error" title={t("Orçamento não excluído")} message={removeError} onDismiss={() => setRemoveError("")} />
            )}
            {!budgets.loading && !budgets.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Wallet size={20} strokeWidth={1.8} />}
                    title={t("Nenhum orçamento")}
                    description={t("Sem orçamento, os agentes usam a IA sem limite de gasto.")}
                    action={newButton}
                />
            ) : list.length > 0 && (
                <div className="ai-usage-table-wrapper">
                    <table className="ai-usage-table" aria-busy={budgets.loading}>
                        <caption className="sr-only">{t("Orçamentos, com o que já foi gasto no período")}</caption>
                        <thead>
                            <tr>
                                <th scope="col">{t("Onde vale")}</th>
                                <th scope="col">{t("Período")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Gasto")}</th>
                                <th scope="col" className="ai-usage-table__number">{t("Limite")}</th>
                                <th scope="col">{t("No limite")}</th>
                                <th scope="col">{t("Situação")}</th>
                                {canManage && <th scope="col"><span className="sr-only">{t("Ações")}</span></th>}
                            </tr>
                        </thead>
                        <tbody>
                            {list.map((budget) => (
                                <tr key={budget.id}>
                                    <td>
                                        {targetText(budget)}
                                        {budget.uncounted_calls > 0 && (
                                            <small className="ai-budget-uncounted">
                                                {budget.unit === "money"
                                                    ? t("Chamadas fora da conta, sem custo em {currency}: {n}", { currency: budget.currency ?? "", n: budget.uncounted_calls })
                                                    : t("Chamadas fora da conta, sem medida: {n}", { n: budget.uncounted_calls })}
                                            </small>
                                        )}
                                    </td>
                                    <td>{periodText(budget.period)}</td>
                                    <td className="ai-usage-table__number">{amountText(budget.spent, budget)}</td>
                                    <td className="ai-usage-table__number">{amountText(budget.limit_value, budget)}</td>
                                    <td>{budget.action === "block" ? t("Bloquear") : t("Só avisar")}</td>
                                    <td><BudgetStatus budget={budget} /></td>
                                    {canManage && (
                                        <td>
                                            <span className="ai-budget-actions">
                                                <IconButton size="sm" label={t("Editar orçamento: {name}", { name: targetText(budget) })} icon={<Pencil size={15} aria-hidden="true" />} onClick={() => setEditing(budget)} />
                                                <IconButton size="sm" variant="danger" label={t("Excluir orçamento: {name}", { name: targetText(budget) })} icon={<Trash2 size={15} aria-hidden="true" />} onClick={() => void remove(budget)} />
                                            </span>
                                        </td>
                                    )}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            {editing && (
                <BudgetDialog
                    base={editing === "new" ? null : editing}
                    targets={targets.data ?? { agents: [], folders: [] }}
                    targetsError={targets.error}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createAiBudget(payload)
                            : await baboonAssistantsApi.updateAiBudget(editing.id, payload);
                        await budgets.reload();
                        setEditing(null);
                        notify({ title: t("Orçamento salvo"), message: targetText(saved), tone: "success" });
                    }}
                />
            )}
        </section>
    );
}

interface DialogProps {
    base: AIBudgetItem | null;
    targets: AIBudgetTargets;
    targetsError: string;
    onClose: () => void;
    onSave: (payload: AIBudgetSave) => Promise<void>;
}

const TOKENS = /^[1-9]\d{0,11}$/;
const MONEY = /^\d{1,12}([.,]\d{1,6})?$/;

function BudgetDialog({ base, targets, targetsError, onClose, onSave }: DialogProps) {
    const [scope, setScope] = useState<AIBudgetSave["scope"]>(base?.scope ?? "agent");
    const [targetId, setTargetId] = useState<number | null>(base?.assistant_id ?? base?.folder_id ?? null);
    const [period, setPeriod] = useState<AIBudgetSave["period"]>(base?.period ?? "month");
    const [unit, setUnit] = useState<AIBudgetSave["unit"]>(base?.unit ?? "tokens");
    const [currency, setCurrency] = useState(base?.currency ?? "USD");
    // O servidor manda "100.000000"; quem edita vê "100".
    const [limit, setLimit] = useState(base ? String(Number(base.limit_value)) : "");
    const [action, setAction] = useState<AIBudgetSave["action"]>(base?.action ?? "warn");

    const options = scope === "agent" ? targets.agents : targets.folders;
    const limitText = limit.trim();
    const limitOk = unit === "tokens"
        ? TOKENS.test(limitText)
        : MONEY.test(limitText) && Number(limitText.replace(",", ".")) > 0;
    const limitError = !limitText || limitOk ? "" : unit === "tokens"
        ? t("Use um número inteiro maior que 0, sem pontos.")
        : t("Use um número maior que 0, como 50 ou 0,25.");
    const currencyError = unit === "tokens" || /^[A-Za-z]{3}$/.test(currency.trim()) ? "" : t("Use o código de 3 letras, como USD ou BRL.");
    const incomplete = !limitOk || Boolean(currencyError) || (scope !== "global" && targetId === null);

    return (
        <AssistantFormDialog
            idPrefix="ai-budget"
            eyebrow={base ? t("Editar orçamento") : t("Novo orçamento")}
            title={base ? targetText(base) : t("Cadastrar orçamento de IA")}
            description={t("Para avisar antes de bloquear, crie dois orçamentos: um que avisa com valor menor e um que bloqueia.")}
            submitLabel={t("Salvar orçamento")}
            errorTitle={t("Orçamento não salvo")}
            submitDisabled={incomplete}
            onClose={onClose}
            onSubmit={() => onSave({
                scope,
                assistant_id: scope === "agent" ? targetId : null,
                folder_id: scope === "folder" ? targetId : null,
                period,
                unit,
                currency: unit === "money" ? currency.trim().toUpperCase() : null,
                limit_value: limitText.replace(",", "."),
                action,
            })}
        >
            {targetsError && <FeedbackBanner tone="error" title={t("Agentes e pastas indisponíveis")} message={targetsError} />}
            <label className="ai-price-form__label" htmlFor="ai-budget-scope">{t("Onde vale")}</label>
            <PremiumSelect
                id="ai-budget-scope"
                value={scope}
                onChange={(event) => {
                    setScope(event.target.value as AIBudgetSave["scope"]);
                    setTargetId(null);
                }}
            >
                <option value="agent">{t("Um agente")}</option>
                <option value="folder">{t("Uma pasta, com as subpastas")}</option>
                <option value="global">{t("Empresa toda")}</option>
            </PremiumSelect>
            {scope !== "global" && (
                <>
                    <label className="ai-price-form__label" htmlFor="ai-budget-target">{scope === "agent" ? t("Agente") : t("Pasta")}</label>
                    <PremiumSelect
                        id="ai-budget-target"
                        value={targetId === null ? "" : String(targetId)}
                        onChange={(event) => setTargetId(event.target.value ? Number(event.target.value) : null)}
                    >
                        <option value="">{scope === "agent" ? t("Escolha o agente") : t("Escolha a pasta")}</option>
                        {options.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </PremiumSelect>
                </>
            )}
            <label className="ai-price-form__label" htmlFor="ai-budget-period">{t("Período")}</label>
            <PremiumSelect id="ai-budget-period" value={period} onChange={(event) => setPeriod(event.target.value as AIBudgetSave["period"])}>
                <option value="day">{t("Por dia")}</option>
                <option value="month">{t("Por mês")}</option>
            </PremiumSelect>
            <label className="ai-price-form__label" htmlFor="ai-budget-unit">{t("Limitar por")}</label>
            <PremiumSelect id="ai-budget-unit" value={unit} onChange={(event) => setUnit(event.target.value as AIBudgetSave["unit"])}>
                <option value="tokens">{t("Tokens (entrada + saída)")}</option>
                <option value="money">{t("Dinheiro")}</option>
            </PremiumSelect>
            {unit === "money" && (
                <TextField
                    id="ai-budget-currency"
                    label={t("Moeda")}
                    description={t("A mesma moeda do preço do modelo. Chamada de modelo sem preço não entra na conta.")}
                    value={currency}
                    maxLength={3}
                    error={currencyError || undefined}
                    onChange={(event) => setCurrency(event.target.value)}
                />
            )}
            <TextField
                id="ai-budget-limit"
                label={t("Limite")}
                inputMode="decimal"
                value={limit}
                error={limitError || undefined}
                onChange={(event) => setLimit(event.target.value)}
            />
            <label className="ai-price-form__label" htmlFor="ai-budget-action">{t("Ao chegar no limite")}</label>
            <PremiumSelect id="ai-budget-action" value={action} onChange={(event) => setAction(event.target.value as AIBudgetSave["action"])}>
                <option value="warn">{t("Só avisar: o agente responde com um aviso")}</option>
                <option value="block">{t("Bloquear: o agente não responde até o próximo período")}</option>
            </PremiumSelect>
        </AssistantFormDialog>
    );
}
