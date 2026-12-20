// ============================================================
// SAVANNAZ BABOON - AGENTES - CANCELAR A PERGUNTA EM ANDAMENTO
// ============================================================
//
// Cada pergunta leva uma chave gerada aqui (run_key). Com ela a
// tela pede o cancelamento enquanto espera a resposta.
//
// - A execução só existe no servidor alguns instantes depois do
//   envio; um 404 logo no começo é tentado de novo, poucas vezes.
// - A chave usa crypto.getRandomValues, que também funciona em
//   http:// na rede interna (randomUUID exige HTTPS).
// ============================================================

import { useCallback, useRef, useState } from "react";

import { useInteraction } from "../../context/useInteraction";
import { baboonAssistantsApi } from "../../services/baboonAssistantsApi";
import { getApiErrorMessage, getApiErrorStatus } from "../../utils/apiErrors";
import { t } from "../../i18n/index.ts";

const RETRIES = 4;
const RETRY_MS = 700;

// UUID versão 4 em minúsculas (36 caracteres), o formato que a API aceita.
export function newRunKey(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
    bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

const wait = (ms: number) => new Promise<void>((resolve) => { window.setTimeout(resolve, ms); });

export function useRunCancel() {
    const { notify } = useInteraction();
    const keyRef = useRef<string | null>(null);
    const requestedRef = useRef(false);
    const [canceling, setCanceling] = useState(false);

    // Chamar antes de enviar a pergunta; devolve a chave a mandar junto.
    const start = useCallback(() => {
        const key = newRunKey();
        keyRef.current = key;
        requestedRef.current = false;
        setCanceling(false);
        return key;
    }, []);

    // Chamar quando a pergunta terminar; diz se foi cancelada pela tela.
    const finish = useCallback(() => {
        const requested = requestedRef.current;
        keyRef.current = null;
        requestedRef.current = false;
        setCanceling(false);
        return requested;
    }, []);

    const cancel = useCallback(async () => {
        const key = keyRef.current;
        if (!key || requestedRef.current) return;
        requestedRef.current = true;
        setCanceling(true);
        for (let attempt = 0; ; attempt += 1) {
            try {
                await baboonAssistantsApi.cancelRun({ run_key: key });
                return;
            } catch (err) {
                if (keyRef.current !== key) return;
                if (getApiErrorStatus(err) === 404 && attempt < RETRIES) {
                    await wait(RETRY_MS);
                    if (keyRef.current !== key) return;
                    continue;
                }
                // 409: a pergunta terminou antes; a resposta chega normalmente.
                if (getApiErrorStatus(err) !== 409) {
                    notify({ title: t("Não foi possível cancelar"), message: getApiErrorMessage(err, t("Tente de novo.")), tone: "danger" });
                }
                requestedRef.current = false;
                setCanceling(false);
                return;
            }
        }
    }, [notify]);

    return { start, finish, cancel, canceling };
}
