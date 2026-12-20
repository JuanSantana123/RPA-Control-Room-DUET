// ============================================================
// SAVANNAZ - AGENTES - PROVEDORES RESERVA
// ============================================================
//
// Lista na ordem de uso. O Lion tenta o próximo quando o provedor
// principal está no limite, sem crédito, sem tempo ou fora do ar.
// Só entra provedor de conversa, sem sessão e que não age em
// sistemas. O servidor confere tudo de novo ao salvar.
// ============================================================

import type { FallbackProvider, ProviderItem } from "../../../types/baboonAssistants";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import { canBeFallback, FALLBACK_PROVIDERS_MAX, fallbackProvidersError } from "./fallbackProviders";
import { t } from "../../../i18n/index.ts";

const ID = "assistant-editor-fallback-provider";

export default function AssistantFallbackProviders({
    value,
    providers,
    mainProviderId,
    onChange,
}: {
    value: FallbackProvider[];
    providers: ProviderItem[];
    mainProviderId: number | null;
    onChange: (next: FallbackProvider[]) => void;
}) {
    const used = new Set(value.map((item) => item.provider_id));
    const free = providers.filter((item) => canBeFallback(item) && item.id !== mainProviderId && !used.has(item.id));
    const error = fallbackProvidersError(value, providers, mainProviderId);
    const cloud = value
        .map((item) => providers.find((provider) => provider.id === item.provider_id))
        .filter((provider): provider is ProviderItem => Boolean(provider?.runs_in_cloud));

    const change = (index: number, next: FallbackProvider) => onChange(value.map((item, i) => (i === index ? next : item)));
    const moveUp = (index: number) => {
        const next = [...value];
        next.splice(index - 1, 0, ...next.splice(index, 1));
        onChange(next);
    };

    return (
        <fieldset className="mcp-role-picker agent-prompts">
            <legend>{t("Provedores reserva (opcional)")}</legend>
            <p className="mcp-role-picker__hint">
                {t("Se o provedor principal estiver no limite, sem crédito, fora do ar ou demorar demais, o Lion tenta estes, nesta ordem, no tempo que sobrar. Chave errada ou pedido recusado no principal não trocam de provedor.")}
            </p>
            {value.length === 0 && <p className="assistant-step__hint">{t("Nenhum provedor reserva.")}</p>}
            {value.map((item, index) => {
                const current = providers.find((provider) => provider.id === item.provider_id) ?? null;
                const options = providers.filter((provider) => provider.id === item.provider_id || free.includes(provider));
                return (
                    <div key={item.provider_id} className="agent-fallback__row" role="group" aria-label={t("Reserva {index}", { index: index + 1 })}>
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor={`${ID}-${index}`}>{t("Reserva {index}", { index: index + 1 })}</label>
                            <PremiumSelect
                                id={`${ID}-${index}`}
                                aria-label={t("Provedor da reserva {index}", { index: index + 1 })}
                                value={String(item.provider_id)}
                                onChange={(event) => change(index, { provider_id: Number(event.target.value), model: null })}
                            >
                                {!current && <option value={item.provider_id}>{t("Provedor nº {provider_id}", { provider_id: item.provider_id })}</option>}
                                {options.map((provider) => (
                                    <option key={provider.id} value={provider.id}>{provider.name}</option>
                                ))}
                            </PremiumSelect>
                        </div>
                        <TextField
                            id={`${ID}-${index}-model`}
                            label={t("Modelo (opcional)")}
                            placeholder={current ? t("Do provedor ({model})", { model: current.model }) : t("Do provedor")}
                            maxLength={80}
                            spellCheck={false}
                            autoComplete="off"
                            value={item.model ?? ""}
                            onChange={(event) => change(index, { ...item, model: event.target.value || null })}
                        />
                        <div className="agent-fallback__actions">
                            <Button
                                variant="ghost"
                                size="sm"
                                disabled={index === 0}
                                aria-label={t("Subir reserva {index}", { index: index + 1 })}
                                onClick={() => moveUp(index)}
                            >
                                {t("Subir")}
                            </Button>
                            <Button
                                variant="ghost"
                                size="sm"
                                aria-label={t("Remover reserva {index}", { index: index + 1 })}
                                onClick={() => onChange(value.filter((_, i) => i !== index))}
                            >
                                {t("Remover")}
                            </Button>
                        </div>
                    </div>
                );
            })}
            <div>
                <Button
                    variant="secondary"
                    size="sm"
                    disabled={free.length === 0 || value.length >= FALLBACK_PROVIDERS_MAX}
                    onClick={() => {
                        const [next] = free;
                        if (next) onChange([...value, { provider_id: next.id, model: null }]);
                    }}
                >
                    {t("Adicionar provedor reserva")}
                </Button>
            </div>
            {free.length === 0 && value.length === 0 && (
                <p className="assistant-step__hint">{t("Não há outro provedor de conversa para usar como reserva. Cadastre em Provedores de IA.")}</p>
            )}
            {error && <p className="mcp-role-picker__warning" role="status">{error}</p>}
            {cloud.length > 0 && (
                <FeedbackBanner
                    tone="warning"
                    title={t("Reserva que roda na nuvem")}
                    message={t("Se a reserva for usada, trechos dos arquivos e as perguntas serão enviados a {cloud}.", { cloud: cloud.map((provider) => provider.name).join(", ") })}
                />
            )}
        </fieldset>
    );
}
