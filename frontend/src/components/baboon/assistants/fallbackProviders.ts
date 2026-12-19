// Regras da lista de provedores reserva (o servidor confere de novo).

import type { FallbackProvider, ProviderItem } from "../../../types/baboonAssistants";

export const FALLBACK_PROVIDERS_MAX = 5;

export function isSessionProvider(provider: ProviderItem | null): boolean {
    return Boolean(provider && provider.template && typeof provider.template === "object" && "sessao" in provider.template);
}

export function canBeFallback(provider: ProviderItem): boolean {
    return provider.purpose === "conversa" && !provider.acts && !isSessionProvider(provider);
}

export function fallbackProvidersError(value: FallbackProvider[], providers: ProviderItem[], mainProviderId: number | null): string {
    if (value.length > 0 && mainProviderId === null) return "Escolha o provedor principal antes dos provedores reserva.";
    for (const item of value) {
        const provider = providers.find((candidate) => candidate.id === item.provider_id);
        if (!provider) return "Um provedor reserva não existe mais. Remova ou troque.";
        if (item.provider_id === mainProviderId) return `"${provider.name}" já é o provedor principal. Tire da reserva.`;
        if (!canBeFallback(provider)) return `"${provider.name}" não serve mais de reserva: ele age em sistemas ou trabalha em sessão.`;
    }
    return "";
}
