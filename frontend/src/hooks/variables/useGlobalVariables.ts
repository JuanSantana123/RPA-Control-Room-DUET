// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - DATA HOOK
// ============================================================
//
// Carrega e mantém atualizada a lista de variáveis globais.
//
// - GET /variables a cada 60 s, sem sobrepor consultas;
// - se a atualização falhar, a última lista válida continua
//   visível e o erro fica disponível com uma ação de repetir;
// - as alterações (criar, editar, excluir) devolvem a própria
//   variável e atualizam a lista local sem esperar o polling.
// ============================================================

import { useRef, useState } from "react";

import { usePollingTask } from "../async/usePollingTask";
import { variablesApi } from "../../services/variablesApi";
import { getApiErrorMessage } from "../../utils/apiErrors";
import type {
    GlobalVariable,
    GlobalVariableCreateRequest,
    GlobalVariableUpdateRequest,
} from "../../types/variables";
import { t } from "../../i18n/index.ts";

const REFRESH_INTERVAL_MS = 60_000;

function sortByName(list: GlobalVariable[]): GlobalVariable[] {
    return [...list].sort((a, b) => a.name.localeCompare(b.name, "pt-BR", { sensitivity: "base" }));
}

export function useGlobalVariables() {
    const [variables, setVariables] = useState<GlobalVariable[]>([]);
    const [loading, setLoading] = useState(true);
    const [refreshing, setRefreshing] = useState(false);
    const [loaded, setLoaded] = useState(false);
    const [error, setError] = useState("");
    const requestSequence = useRef(0);

    const load = async (signal?: AbortSignal) => {
        const requestId = ++requestSequence.current;
        setRefreshing(true);
        try {
            const list = await variablesApi.list(signal);
            if (requestId !== requestSequence.current) return;
            setVariables(sortByName(list));
            setLoaded(true);
            setError("");
        } catch (err) {
            if (signal?.aborted || requestId !== requestSequence.current) return;
            setError(getApiErrorMessage(err, t("Não foi possível carregar as variáveis.")));
        } finally {
            if (!signal?.aborted && requestId === requestSequence.current) {
                setLoading(false);
                setRefreshing(false);
            }
        }
    };

    usePollingTask((signal) => load(signal), { intervalMs: REFRESH_INTERVAL_MS });

    const replace = (variable: GlobalVariable) => {
        setVariables((current) => sortByName([
            ...current.filter((item) => item.id !== variable.id),
            variable,
        ]));
    };

    const create = async (payload: GlobalVariableCreateRequest) => {
        const variable = await variablesApi.create(payload);
        replace(variable);
        return variable;
    };

    const update = async (id: number, payload: GlobalVariableUpdateRequest) => {
        const variable = await variablesApi.update(id, payload);
        replace(variable);
        return variable;
    };

    const remove = async (variable: GlobalVariable) => {
        await variablesApi.remove(variable.id, { confirm_name: variable.name });
        setVariables((current) => current.filter((item) => item.id !== variable.id));
    };

    return {
        variables,
        loading,
        refreshing,
        loaded,
        error,
        reload: () => load(),
        create,
        update,
        remove,
    };
}
