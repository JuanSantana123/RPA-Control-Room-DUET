// ============================================================
// SAVANNAZ - IA > USO E CUSTOS > ORÇAMENTOS
// ============================================================
//
// Aviso quando o uso chega a um limite de tokens ou de dinheiro por
// dia ou por mês, para um agente, uma pasta (com as subpastas) ou a
// empresa toda. É só uma indicação: o agente continua respondendo e
// quem pergunta não vê nada. O e-mail é opcional.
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
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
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
    return <span className="mcp-status mcp-status--warning">{t("Limite atingido")}</span>;
}

function emailText(budget: AIBudgetItem): string {
    if (!budget.email.enabled) return "";
    if (budget.email.status === "sent") return t("E-mail enviado");
    if (budget.email.status === "sending") return t("Enviando e-mail");
    if (budget.email.status === "partial") return t("E-mail enviado só para parte da lista");
    if (budget.email.status === "failed") return t("E-mail não enviado. Confira o e-mail do Lion.");
    return t("Avisa por e-mail");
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
            description: t("O aviso deixa de valer. O uso já gravado não muda."),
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
                description={t("Um orçamento só avisa quando o uso chega ao limite. O agente continua respondendo.")}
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
                    description={t("Crie um orçamento para receber um aviso quando o uso chegar ao limite.")}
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
                                    <td>
                                        <BudgetStatus budget={budget} />
                                        {budget.email.enabled && <small className="ai-budget-uncounted">{emailText(budget)}</small>}
                                    </td>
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
                    targets={targets.data ?? { agents: [], folders: [], email_ready: true }}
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

const EMAIL_FIELDS = ["{{nome}}", "{{gasto}}", "{{limite}}", "{{periodo}}"].join(", ");

function defaultSubject(): string {
    return t("Limite de IA atingido: {name}", { name: "{{nome}}" });
}

function defaultBody(): string {
    return [
        t("O uso de IA chegou ao limite."),
        "",
        t("Onde vale: {name}", { name: "{{nome}}" }),
        t("Gasto: {spent}", { spent: "{{gasto}}" }),
        t("Limite: {limit}", { limit: "{{limite}}" }),
        t("Período: {period}", { period: "{{periodo}}" }),
        "",
        t("Este valor é uma estimativa. O valor oficial está no provedor da IA."),
    ].join("\n");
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

    const [emailOn, setEmailOn] = useState(base?.email.enabled ?? false);
    const [emailTo, setEmailTo] = useState((base?.email.to ?? []).join("\n"));
    const [subject, setSubject] = useState(base?.email.subject || defaultSubject());
    const [body, setBody] = useState(base?.email.body || defaultBody());

    const recipients = emailTo.split(/[\s,;]+/).filter(Boolean);
    const emailIncomplete = emailOn && (!recipients.length || !subject.trim() || !body.trim());

    const options = scope === "agent" ? targets.agents : targets.folders;
    const limitText = limit.trim();
    const limitOk = unit === "tokens"
        ? TOKENS.test(limitText)
        : MONEY.test(limitText) && Number(limitText.replace(",", ".")) > 0;
    const limitError = !limitText || limitOk ? "" : unit === "tokens"
        ? t("Use um número inteiro maior que 0, sem pontos.")
        : t("Use um número maior que 0, como 50 ou 0,25.");
    const currencyError = unit === "tokens" || /^[A-Za-z]{3}$/.test(currency.trim()) ? "" : t("Use o código de 3 letras, como USD ou BRL.");
    const incomplete = !limitOk || Boolean(currencyError) || (scope !== "global" && targetId === null) || emailIncomplete;

    return (
        <AssistantFormDialog
            idPrefix="ai-budget"
            eyebrow={base ? t("Editar orçamento") : t("Novo orçamento")}
            title={base ? targetText(base) : t("Cadastrar orçamento de IA")}
            description={t("O agente continua respondendo e quem pergunta não vê o aviso. Para barrar o gasto, configure o limite no provedor da IA.")}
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
                email: { enabled: emailOn, to: recipients, subject, body },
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
            <label className="ai-price-form__label" htmlFor="ai-budget-unit">{t("Contar por")}</label>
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
            <Switch
                label={t("Enviar e-mail")}
                description={t("Envia uma vez por período, quando o uso chega ao limite.")}
                checked={emailOn}
                onChange={(event) => setEmailOn(event.target.checked)}
            />
            {emailOn && (
                <>
                    {!targetsError && !targets.email_ready && (
                        <FeedbackBanner
                            tone="warning"
                            title={t("E-mail do Lion não configurado")}
                            message={t("O aviso só sai depois de configurar e testar em Administração > Configurações > E-mail.")}
                        />
                    )}
                    <TextAreaField
                        id="ai-budget-email-to"
                        label={t("Quem recebe")}
                        description={t("Um e-mail por linha, até 20.")}
                        rows={3}
                        value={emailTo}
                        onChange={(event) => setEmailTo(event.target.value)}
                    />
                    <TextField
                        id="ai-budget-email-subject"
                        label={t("Assunto")}
                        value={subject}
                        maxLength={200}
                        onChange={(event) => setSubject(event.target.value)}
                    />
                    <TextAreaField
                        id="ai-budget-email-body"
                        label={t("Texto do e-mail")}
                        description={t("O Lion preenche estes campos no assunto e no texto: {fields}.", { fields: EMAIL_FIELDS })}
                        rows={9}
                        value={body}
                        maxLength={5000}
                        onChange={(event) => setBody(event.target.value)}
                    />
                </>
            )}
        </AssistantFormDialog>
    );
}
