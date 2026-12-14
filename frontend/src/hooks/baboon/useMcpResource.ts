// ============================================================
// SAVANNAZ BABOON - MCP - CARREGAMENTO DE DADOS
// ============================================================
//
// Carrega um recurso do MCP sob demanda (sem polling).
//
// - cancela a leitura anterior ao recarregar ou desmontar;
// - mantém os últimos dados válidos quando uma atualização
//   falha, e mostra o erro com ação explícita de tentar de novo;
// - erros de leitura ficam separados dos erros de ações.
// ============================================================

import { useCallback, useEffect, useRef, useState } from "react";

import { getApiErrorMessage } from "../../utils/apiErrors";

export interface McpResourceState<T> {
    data: T | null;
    loading: boolean;
    error: string;
    reload: () => Promise<void>;
    replace: (updater: (current: T | null) => T | null) => void;
}

export function useMcpResource<T>(
    load: (signal: AbortSignal) => Promise<T>,
    { enabled, errorMessage }: { enabled: boolean; errorMessage: string },
): McpResourceState<T> {
    const [data, setData] = useState<T | null>(null);
    const [loading, setLoading] = useState(enabled);
    const [error, setError] = useState("");
    const controllerRef = useRef<AbortController | null>(null);
    const loadRef = useRef(load);

    useEffect(() => {
        loadRef.current = load;
    }, [load]);

    const reload = useCallback(async () => {
        controllerRef.current?.abort();
        const controller = new AbortController();
        controllerRef.current = controller;
        setLoading(true);
        try {
            const result = await loadRef.current(controller.signal);
            if (controller.signal.aborted) return;
            setData(result);
            setError("");
        } catch (err) {
            if (controller.signal.aborted) return;
            setError(getApiErrorMessage(err, errorMessage));
        } finally {
            if (!controller.signal.aborted) setLoading(false);
        }
    }, [errorMessage]);

    // Recarrega quando a função de leitura muda (por exemplo, filtros).
    // Adiado para o próximo ciclo, como nos demais hooks de leitura.
    useEffect(() => {
        if (!enabled) return undefined;
        const initialLoad = window.setTimeout(() => void reload(), 0);
        return () => {
            window.clearTimeout(initialLoad);
            controllerRef.current?.abort();
        };
    }, [enabled, load, reload]);

    const replace = useCallback((updater: (current: T | null) => T | null) => {
        setData((current) => updater(current));
    }, []);

    return { data, loading, error, reload, replace };
}
