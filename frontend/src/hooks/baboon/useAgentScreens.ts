// ============================================================
// SAVANNAZ BABOON - AGENTES - CHAVE "TELAS NOVAS"
// ============================================================
//
// Lê a chave global "Telas novas de Agentes" (GET /ui-flags).
// Desligada por padrão. Se a leitura falhar, as telas atuais
// continuam (nada novo aparece sem a chave confirmada).
// Só quem gerencia muda a chave, na aba Configurações.
// ============================================================

import { useCallback } from "react";

import { baboonAssistantsApi } from "../../services/baboonAssistantsApi";
import { useMcpResource } from "./useMcpResource";
import { t } from "../../i18n/index.ts";

export interface AgentScreensState {
    newScreens: boolean;
    loading: boolean;
    save: (next: boolean) => Promise<void>;
}

export function useAgentScreens(enabled: boolean): AgentScreensState {
    const flags = useMcpResource(baboonAssistantsApi.uiFlags, {
        enabled,
        errorMessage: t("Não foi possível ler a chave das telas dos Agentes."),
    });
    const { replace } = flags;

    const save = useCallback(async (next: boolean) => {
        const saved = await baboonAssistantsApi.saveNewScreens(next);
        replace(() => saved);
    }, [replace]);

    return { newScreens: Boolean(flags.data?.new_screens), loading: flags.loading, save };
}
