// ============================================================
// OCUPAÇÃO DAS MÁQUINAS DE IA
// Perguntas rodando sobre o limite, perguntas esperando a vez e o
// robô que está rodando em cada Device. A contagem vem do banco
// (execuções dos agentes), não da memória do navegador.
// ============================================================

import { useState } from "react";

import { usePollingTask } from "../async/usePollingTask";
import { baboonAssistantsApi } from "../../services/baboonAssistantsApi";
import type { DeviceOccupancyItem } from "../../types/baboonAssistants";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { t } from "../../i18n/index.ts";

export function useDeviceOccupancy(enabled: boolean) {
    const [byAgent, setByAgent] = useState<Record<string, DeviceOccupancyItem>>({});
    const [error, setError] = useState("");

    const load = async (signal?: AbortSignal) => {
        try {
            const items = await baboonAssistantsApi.listDeviceOccupancy(signal);
            if (signal?.aborted) return;
            const next: Record<string, DeviceOccupancyItem> = {};
            for (const item of items) next[item.agent_id] = item;
            setByAgent(next);
            setError("");
        } catch (err) {
            if (signal?.aborted) return;
            // Mantém a última ocupação válida visível; só avisa a falha.
            setError(getApiErrorMessage(err, t("Não foi possível atualizar a ocupação das máquinas.")));
        }
    };

    usePollingTask(async (signal) => { await load(signal); }, { enabled, intervalMs: 10_000 });

    return { byAgent, error, reload: () => load() };
}
