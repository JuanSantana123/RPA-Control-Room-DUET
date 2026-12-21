// ============================================================
// SAVANNAZ BABOON - IA > USO E CUSTOS > PREÇOS
// ============================================================
//
// Preço por milhão de tokens de cada modelo, em versões.
// Um preço nunca é editado: mudar o valor cria uma versão nova,
// que vale a partir da data escolhida. Assim o custo de uma
// chamada antiga fica sempre o mesmo. Campo vazio quer dizer
// "sem preço" (a chamada fica sem custo), nunca 0.
// ============================================================

import { Plus, Tags } from "lucide-react";
import { useMemo, useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { intlLocale, t } from "../../../i18n/index.ts";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AIPriceItem, AIPriceSave, ProviderItem } from "../../../types/baboonAssistants";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatCost } from "./aiUsageFormat";

type PriceField = "input_per_million" | "output_per_million" | "cache_read_per_million" | "cache_write_per_million";

const PRICE_FIELDS: { key: PriceField; get label(): string }[] = [
    { key: "input_per_million", get label() { return t("Entrada"); } },
    { key: "output_per_million", get label() { return t("Saída"); } },
    { key: "cache_read_per_million", get label() { return t("Leitura do cache"); } },
    { key: "cache_write_per_million", get label() { return t("Gravação no cache"); } },
];

const DECIMAL = /^\d{1,12}([.,]\d{1,8})?$/;

interface Props {
    canManage: boolean;
}

export default function AssistantPricesPanel({ canManage }: Props) {
    const { notify } = useInteraction();
    const prices = useMcpResource(baboonAssistantsApi.listAiPrices, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os preços."),
    });
    const providers = useMcpResource(baboonAssistantsApi.listProviders, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar os provedores."),
    });
    const [creating, setCreating] = useState<AIPriceItem | "new" | null>(null);
    const list = prices.data ?? [];
    const dateFormat = new Intl.DateTimeFormat(intlLocale(), { dateStyle: "short", timeStyle: "short" });

    return (
        <section className="agent-page-section ai-usage" aria-label={t("Preços dos modelos")}>
            <PanelHeader
                icon={<Tags size={18} aria-hidden="true" />}
                title={t("Preços dos modelos")}
                description={t("Valor por milhão de tokens. Mudar um preço cria uma versão nova; o custo já gasto não muda.")}
                actions={canManage ? (
                    <Button variant="primary" size="sm" onClick={() => setCreating("new")}>
                        <Plus size={15} aria-hidden="true" />{t("Novo preço")}
                    </Button>
                ) : undefined}
            />
            {prices.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Preços desatualizados")}
                    message={prices.error}
                    action={{ label: t("Tentar de novo"), onClick: prices.reload, busy: prices.loading }}
                />
            )}
            {!prices.loading && !prices.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Tags size={20} strokeWidth={1.8} />}
                    title={t("Nenhum preço cadastrado")}
                    description={t("Sem preço, o Lion mostra os tokens das chamadas, mas não o custo.")}
                    action={canManage ? (
                        <Button variant="primary" size="sm" onClick={() => setCreating("new")}>
                            <Plus size={15} aria-hidden="true" />{t("Novo preço")}
                        </Button>
                    ) : undefined}
                />
            ) : list.length > 0 && (
                <div className="ai-usage-table-wrapper">
                    <table className="ai-usage-table" aria-busy={prices.loading}>
                        <caption className="sr-only">{t("Preços por provedor e modelo, com as versões")}</caption>
                        <thead>
                            <tr>
                                <th scope="col">{t("Provedor e modelo")}</th>
                                <th scope="col">{t("Versão")}</th>
                                {PRICE_FIELDS.map((field) => <th key={field.key} scope="col" className="ai-usage-table__number">{field.label}</th>)}
                                <th scope="col">{t("Vale desde")}</th>
                                {canManage && <th scope="col"><span className="sr-only">{t("Ações")}</span></th>}
                            </tr>
                        </thead>
                        <tbody>
                            {list.map((price) => (
                                <tr key={price.id} className={price.current ? undefined : "ai-usage-table__old"}>
                                    <td>
                                        <span className="ai-usage-table__provider">{price.provider_name ?? t("Provedor excluído")}</span>
                                        <code>{price.model}</code>
                                    </td>
                                    <td>
                                        {t("v{n}", { n: price.version })}
                                        {price.current && <span className="mcp-status mcp-status--active ai-usage-table__badge">{t("Vigente")}</span>}
                                    </td>
                                    {PRICE_FIELDS.map((field) => (
                                        <td key={field.key} className="ai-usage-table__number">
                                            {price[field.key] === null ? t("Sem preço") : formatCost(price[field.key] as string, price.currency)}
                                        </td>
                                    ))}
                                    <td>{dateFormat.format(new Date(price.valid_from))}</td>
                                    {canManage && (
                                        <td>
                                            {price.current && price.provider_id !== null && (
                                                <Button variant="ghost" size="sm" onClick={() => setCreating(price)}>{t("Nova versão")}</Button>
                                            )}
                                        </td>
                                    )}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            {creating && (
                <PriceDialog
                    base={creating === "new" ? null : creating}
                    providers={providers.data ?? []}
                    providersError={providers.error}
                    onClose={() => setCreating(null)}
                    onSave={async (payload) => {
                        const saved = await baboonAssistantsApi.createAiPrice(payload);
                        await prices.reload();
                        setCreating(null);
                        notify({ title: t("Preço salvo"), message: t("{model}, versão {n}", { model: saved.model, n: saved.version }), tone: "success" });
                    }}
                />
            )}
        </section>
    );
}

interface DialogProps {
    base: AIPriceItem | null;
    providers: ProviderItem[];
    providersError: string;
    onClose: () => void;
    onSave: (payload: AIPriceSave) => Promise<void>;
}

function PriceDialog({ base, providers, providersError, onClose, onSave }: DialogProps) {
    const [providerId, setProviderId] = useState<number | null>(base?.provider_id ?? null);
    const [model, setModel] = useState(base?.model ?? "");
    const [currency, setCurrency] = useState(base?.currency ?? "USD");
    const [values, setValues] = useState<Record<PriceField, string>>({
        input_per_million: base?.input_per_million ?? "",
        output_per_million: base?.output_per_million ?? "",
        cache_read_per_million: base?.cache_read_per_million ?? "",
        cache_write_per_million: base?.cache_write_per_million ?? "",
    });
    const [validFrom, setValidFrom] = useState("");

    const provider = providers.find((item) => item.id === providerId) ?? null;
    const modelOptions = useMemo(() => {
        if (!provider) return [];
        return Array.from(new Set([provider.model, ...provider.model_options].filter(Boolean)));
    }, [provider]);
    const errors: Partial<Record<PriceField, string>> = {};
    for (const field of PRICE_FIELDS) {
        const text = values[field.key].trim();
        if (text && !DECIMAL.test(text)) errors[field.key] = t("Use só números, como 3 ou 0,25.");
    }
    const currencyError = /^[A-Za-z]{3}$/.test(currency.trim()) ? "" : t("Use o código de 3 letras, como USD ou BRL.");
    const incomplete = providerId === null || !model.trim() || Boolean(currencyError) || Object.keys(errors).length > 0;

    return (
        <AssistantFormDialog
            idPrefix="ai-price"
            eyebrow={base ? t("Nova versão do preço") : t("Novo preço")}
            title={base ? base.model : t("Cadastrar preço de modelo")}
            description={t("Valor por milhão de tokens. Deixe vazio o que o provedor não cobra à parte ou que você não sabe: vazio fica \"sem preço\", nunca 0.")}
            submitLabel={t("Salvar preço")}
            errorTitle={t("Preço não salvo")}
            submitDisabled={incomplete}
            onClose={onClose}
            onSubmit={async () => {
                const payload: AIPriceSave = {
                    provider_id: providerId as number,
                    model: model.trim(),
                    currency: currency.trim().toUpperCase(),
                    valid_from: validFrom ? new Date(validFrom).toISOString() : null,
                };
                for (const field of PRICE_FIELDS) {
                    const text = values[field.key].trim().replace(",", ".");
                    payload[field.key] = text || null;
                }
                await onSave(payload);
            }}
        >
            {providersError && <FeedbackBanner tone="error" title={t("Provedores indisponíveis")} message={providersError} />}
            <label className="ai-price-form__label" htmlFor="ai-price-provider">{t("Provedor")}</label>
            <PremiumSelect
                id="ai-price-provider"
                value={providerId === null ? "" : String(providerId)}
                disabled={Boolean(base)}
                onChange={(event) => setProviderId(event.target.value ? Number(event.target.value) : null)}
            >
                <option value="">{t("Escolha o provedor")}</option>
                {base && base.provider_id !== null && !provider && <option value={base.provider_id}>{base.provider_name ?? t("Provedor nº {id}", { id: base.provider_id })}</option>}
                {providers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </PremiumSelect>
            <TextField
                id="ai-price-model"
                label={t("Modelo")}
                description={modelOptions.length > 0 ? t("Modelos deste provedor: {models}", { models: modelOptions.join(", ") }) : t("O nome exato do modelo, como o provedor chama.")}
                value={model}
                readOnly={Boolean(base)}
                maxLength={80}
                list={modelOptions.length > 0 ? "ai-price-model-options" : undefined}
                onChange={(event) => setModel(event.target.value)}
            />
            {modelOptions.length > 0 && (
                <datalist id="ai-price-model-options">
                    {modelOptions.map((option) => <option key={option} value={option} />)}
                </datalist>
            )}
            <TextField
                id="ai-price-currency"
                label={t("Moeda")}
                value={currency}
                maxLength={3}
                error={currencyError || undefined}
                onChange={(event) => setCurrency(event.target.value)}
            />
            <div className="ai-price-form__grid">
                {PRICE_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`ai-price-${field.key}`}
                        label={field.label}
                        inputMode="decimal"
                        placeholder={t("sem preço")}
                        value={values[field.key]}
                        error={errors[field.key]}
                        onChange={(event) => setValues((current) => ({ ...current, [field.key]: event.target.value }))}
                    />
                ))}
            </div>
            <TextField
                id="ai-price-valid-from"
                type="datetime-local"
                label={t("Vale a partir de")}
                description={t("Vazio: vale a partir de agora. Chamadas antes desta data seguem o preço anterior.")}
                value={validFrom}
                onChange={(event) => setValidFrom(event.target.value)}
            />
        </AssistantFormDialog>
    );
}
