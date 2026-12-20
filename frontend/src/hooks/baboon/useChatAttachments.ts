// ============================================================
// SAVANNAZ BABOON - AGENTES - ANEXOS DO PEDIDO (ESTADO)
// ============================================================
//
// Anexos ainda não enviados de um agente (publicado ou rascunho).
// Voltam ao reabrir o agente; somem depois que a pergunta vai.
// ============================================================

import { useCallback, useEffect, useState } from "react";

import { baboonAssistantsApi } from "../../services/baboonAssistantsApi";
import type { ChatAttachmentItem } from "../../types/baboonAssistants";
import { getApiErrorMessage } from "../../utils/apiErrors";
import { t } from "../../i18n/index.ts";

export interface ChatAttachmentsState {
    items: ChatAttachmentItem[];
    uploading: boolean;
    error: string;
    clearError: () => void;
    upload: (files: File[]) => Promise<void>;
    remove: (id: number) => Promise<void>;
    // Depois de enviar a pergunta: os anexos já foram com ela.
    sent: () => void;
}

export function useChatAttachments(assistantId: number | null, draft: boolean, enabled: boolean): ChatAttachmentsState {
    const [items, setItems] = useState<ChatAttachmentItem[]>([]);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!enabled || assistantId === null) {
            const reset = window.setTimeout(() => setItems([]), 0);
            return () => window.clearTimeout(reset);
        }
        const controller = new AbortController();
        baboonAssistantsApi.listAttachments(assistantId, draft, controller.signal)
            // Só aceita lista: uma resposta fora do contrato não pode travar o envio.
            .then((list) => setItems(Array.isArray(list) ? list : []))
            .catch(() => {
                if (!controller.signal.aborted) setItems([]);
            });
        return () => controller.abort();
    }, [assistantId, draft, enabled]);

    const upload = useCallback(async (files: File[]) => {
        if (assistantId === null || files.length === 0) return;
        setUploading(true);
        setError("");
        try {
            for (const file of files) {
                try {
                    const saved = await baboonAssistantsApi.uploadAttachment(assistantId, draft, file);
                    setItems((current) => [...current, saved]);
                } catch (err) {
                    setError(`${file.name}: ${getApiErrorMessage(err, t("Não foi possível anexar o arquivo."))}`);
                    break;
                }
            }
        } finally {
            setUploading(false);
        }
    }, [assistantId, draft]);

    const remove = useCallback(async (id: number) => {
        setError("");
        try {
            await baboonAssistantsApi.removeAttachment(id);
            setItems((current) => current.filter((item) => item.id !== id));
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível tirar o anexo.")));
        }
    }, []);

    const sent = useCallback(() => setItems([]), []);
    const clearError = useCallback(() => setError(""), []);

    return { items, uploading, error, clearError, upload, remove, sent };
}
