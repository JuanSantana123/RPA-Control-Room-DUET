// ============================================================
// SAVANNAZ BABOON - AGENTES - ANEXOS DO CHAT
// ============================================================
//
// Arquivo que a pessoa anexa a um pedido no chat.
//
// - O anexo é privado: só quem anexou vê e baixa. Vence no prazo
//   de Configurações; tipos e tamanho também vêm de lá e quem
//   confere é o servidor (aqui só mostramos o erro dele).
// - Anexos ainda não enviados voltam ao reabrir o agente.
// - "Guardar numa base" exige o nível contribuir na base. Quem lê
//   a base passa a ver o arquivo; por isso o aviso antes.
// - Nome de arquivo é texto do usuário: exibido como texto simples.
// ============================================================

import { BookPlus, FileWarning, Paperclip, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";

import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { ChatAttachmentsState } from "../../../hooks/baboon/useChatAttachments";
import type { KnowledgeBaseItem, MessageAttachment } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { IconButton } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatBytes } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";

export function AttachButton({
    id,
    disabled,
    uploading,
    onFiles,
}: {
    id: string;
    disabled: boolean;
    uploading: boolean;
    onFiles: (files: File[]) => void;
}) {
    const inputRef = useRef<HTMLInputElement | null>(null);
    const choose = (event: ChangeEvent<HTMLInputElement>) => {
        const files = Array.from(event.target.files ?? []);
        event.target.value = "";
        if (files.length) onFiles(files);
    };
    return (
        <>
            <input ref={inputRef} id={id} type="file" multiple hidden tabIndex={-1} onChange={choose} />
            <IconButton
                label={t("Anexar arquivo a este pedido")}
                icon={<Paperclip size={16} aria-hidden="true" />}
                busy={uploading}
                loadingLabel={t("Anexando")}
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
            />
        </>
    );
}

export function PendingAttachments({
    state,
    disabled,
}: {
    state: ChatAttachmentsState;
    disabled: boolean;
}) {
    if (state.items.length === 0 && !state.error) return null;
    return (
        <div className="assistant-attachments">
            {state.items.length > 0 && (
                <ul className="assistant-attachments__list" aria-label={t("Anexos deste pedido")}>
                    {state.items.map((item) => (
                        <li key={item.id} className="assistant-attachment">
                            {item.status === "sem_texto" && <FileWarning size={14} aria-hidden="true" />}
                            <span className="assistant-attachment__name" title={item.name}>{item.name}</span>
                            <small>
                                {item.status === "sem_texto" ? t("sem texto legível") : formatBytes(item.size_bytes)}
                            </small>
                            <IconButton
                                label={t("Tirar o anexo {name}", { name: item.name })}
                                icon={<X size={14} aria-hidden="true" />}
                                disabled={disabled}
                                onClick={() => void state.remove(item.id)}
                            />
                        </li>
                    ))}
                </ul>
            )}
            {state.error && (
                <FeedbackBanner tone="error" title={t("Anexo não enviado")} message={state.error} onDismiss={state.clearError} />
            )}
        </div>
    );
}

// Escolher a base onde guardar um anexo já enviado.
export function IncorporateDialog({
    attachment,
    onClose,
    onDone,
}: {
    attachment: MessageAttachment;
    onClose: () => void;
    onDone: (baseName: string) => void;
}) {
    const [bases, setBases] = useState<KnowledgeBaseItem[] | null>(null);
    const [loadError, setLoadError] = useState("");
    const [baseId, setBaseId] = useState<number | null>(null);

    useEffect(() => {
        const controller = new AbortController();
        baboonAssistantsApi.listKnowledgeBases(controller.signal)
            .then((list) => setBases(list))
            .catch((err) => {
                if (!controller.signal.aborted) setLoadError(getApiErrorMessage(err, t("Não foi possível carregar as bases.")));
            });
        return () => controller.abort();
    }, []);

    const writable = useMemo(
        () => (bases ?? []).filter((item) => item.my_level === "contribuir" || item.my_level === "promover"),
        [bases],
    );
    const chosen = writable.find((item) => item.id === baseId) ?? null;

    const save = async () => {
        if (!chosen) return;
        await baboonAssistantsApi.incorporateAttachment(attachment.id, chosen.id);
        onDone(chosen.name);
    };

    return (
        <AssistantFormDialog
            idPrefix="assistant-incorporate"
            eyebrow={t("Anexo")}
            title={t("Guardar numa base")}
            description={t("O arquivo \"{name}\" vira um documento da base escolhida.", { name: attachment.name })}
            icon={<BookPlus size={20} strokeWidth={1.8} />}
            submitLabel={t("Guardar na base")}
            errorTitle={t("Anexo não guardado")}
            submitDisabled={!chosen}
            onSubmit={save}
            onClose={onClose}
        >
            {loadError && <FeedbackBanner tone="error" title={t("Bases não carregadas")} message={loadError} />}
            {bases !== null && writable.length === 0 && (
                <p className="assistant-chat__hint">{t("Você não tem o nível contribuir em nenhuma base.")}</p>
            )}
            {writable.length > 0 && (
                <>
                    <label className="ui-field__label" htmlFor="assistant-incorporate-base">{t("Base de conhecimento")}</label>
                    <PremiumSelect
                        id="assistant-incorporate-base"
                        value={baseId === null ? "" : String(baseId)}
                        onChange={(event) => setBaseId(event.target.value ? Number(event.target.value) : null)}
                    >
                        <option value="">{t("Escolha a base")}</option>
                        {writable.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </PremiumSelect>
                    <FeedbackBanner
                        tone="warning"
                        title={t("O arquivo deixa de ser privado")}
                        message={t("Quem lê a base passa a ver este arquivo e os agentes ligados a ela podem citá-lo.")}
                    />
                </>
            )}
        </AssistantFormDialog>
    );
}
