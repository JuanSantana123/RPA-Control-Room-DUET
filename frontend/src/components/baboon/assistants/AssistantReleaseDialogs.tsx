// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - VERSÕES E TESTE DO RASCUNHO
// ============================================================
//
// Rascunho e versões, como nos robôs:
// - Editar muda só o rascunho. Quem conversa usa a versão
//   publicada até alguém clicar em Publicar.
// - "Testar rascunho": conversa com o rascunho, sem publicar. Essa
//   conversa não aparece na lista de ninguém; a tela guarda as
//   mensagens enquanto o diálogo está aberto.
// - "Versões": lista as cópias publicadas. "Voltar para esta
//   versão" faz quem conversa usar a cópia escolhida; o rascunho
//   não muda. O servidor recusa se algo dela foi excluído.
//
// Usam a moldura de AssistantFormDialog, sem formulário.
// Sem diálogo dentro de diálogo: confirmações ficam na própria
// janela, porque o foco do diálogo de fora continuaria preso.
// ============================================================

import { FlaskConical, History, Send } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AssistantAdminItem, MessageItem, PendingAction } from "../../../types/baboonAssistants";
import { getApiErrorMessage, getApiErrorStatus } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { TextAreaField } from "../../ui/TextAreaField";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatAssistantDate } from "./assistantFormat";
import { MessageBubble, PendingActionCard } from "./AssistantMessageParts";

const QUESTION_LIMIT = 4000;

export function AssistantReleasesDialog({
    assistant,
    canManage,
    onRestored,
    onClose,
}: {
    assistant: AssistantAdminItem;
    canManage: boolean;
    onRestored: (item: AssistantAdminItem, versionNumber: number) => void;
    onClose: () => void;
}) {
    const load = useCallback((signal: AbortSignal) => baboonAssistantsApi.listReleases(assistant.id, signal), [assistant.id]);
    const releases = useMcpResource(load, { enabled: true, errorMessage: "Não foi possível carregar as versões." });
    const [confirmingId, setConfirmingId] = useState<number | null>(null);
    const [restoringId, setRestoringId] = useState<number | null>(null);
    const [error, setError] = useState("");
    const list = releases.data ?? [];

    const restore = async (releaseId: number, versionNumber: number) => {
        setRestoringId(releaseId);
        setError("");
        try {
            const updated = await baboonAssistantsApi.restoreRelease(assistant.id, releaseId);
            setConfirmingId(null);
            onRestored(updated, versionNumber);
            await releases.reload();
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível voltar para esta versão."));
        } finally {
            setRestoringId(null);
        }
    };

    return (
        <AssistantFormDialog
            wide
            idPrefix="assistant-releases"
            eyebrow="Versões publicadas"
            title={assistant.name}
            description="Quem conversa usa a versão marcada Em uso. Voltar para outra versão não muda o rascunho."
            icon={<History size={20} strokeWidth={1.8} />}
            busy={restoringId !== null}
            onClose={onClose}
            footer={<Button variant="ghost" onClick={onClose} disabled={restoringId !== null}>Fechar</Button>}
        >
            {releases.error && (
                <FeedbackBanner
                    tone="error"
                    title="Versões desatualizadas"
                    message={releases.error}
                    action={{ label: "Tentar de novo", onClick: releases.reload, busy: releases.loading }}
                />
            )}
            {error && <FeedbackBanner tone="error" title="Versão não trocada" message={error} onDismiss={() => setError("")} />}
            {!releases.loading && !releases.error && list.length === 0 ? (
                <EmptyState compact icon={<History size={20} strokeWidth={1.8} />} title="Nenhuma versão publicada" description="Clique em Publicar na lista para criar a v1." />
            ) : (
                <ul className="mcp-tool-list assistant-release-list" aria-busy={releases.loading}>
                    {list.map((release) => (
                        <li key={release.id} className="mcp-tool-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{`v${release.version_number}`}</strong>
                                <p>
                                    {`Publicada em ${formatAssistantDate(release.published_at)}`}
                                    {release.published_by_username ? ` por ${release.published_by_username}` : ""}
                                </p>
                                <p>{release.provider_name ? `Provedor: ${release.provider_name}${release.model ? ` · ${release.model}` : ""}` : "Sem provedor (a fonte responde)"}</p>
                            </div>
                            <div className="mcp-tool-row__actions">
                                {release.live ? (
                                    <span className="mcp-status mcp-status--active">Em uso</span>
                                ) : canManage && confirmingId === release.id ? (
                                    <>
                                        <Button variant="ghost" size="sm" disabled={restoringId !== null} onClick={() => setConfirmingId(null)}>
                                            Cancelar
                                        </Button>
                                        <Button
                                            variant="primary"
                                            size="sm"
                                            busy={restoringId === release.id}
                                            loadingLabel="Trocando"
                                            onClick={() => void restore(release.id, release.version_number)}
                                        >
                                            {`Confirmar: usar v${release.version_number}`}
                                        </Button>
                                    </>
                                ) : canManage ? (
                                    <Button variant="secondary" size="sm" disabled={restoringId !== null} onClick={() => setConfirmingId(release.id)}>
                                        Voltar para esta versão
                                    </Button>
                                ) : null}
                            </div>
                        </li>
                    ))}
                </ul>
            )}
        </AssistantFormDialog>
    );
}

let draftMessageId = 0;
function localQuestion(content: string): MessageItem {
    draftMessageId -= 1;
    return { id: draftMessageId, role: "user", content, files: [], notices: [], images: [], created_at: new Date().toISOString() };
}

export function AssistantDraftTestDialog({
    assistant,
    onClose,
}: {
    assistant: AssistantAdminItem;
    onClose: () => void;
}) {
    const [messages, setMessages] = useState<MessageItem[]>([]);
    const [conversationId, setConversationId] = useState<number | null>(null);
    const [pending, setPending] = useState<PendingAction | null>(null);
    const [question, setQuestion] = useState("");
    const [sending, setSending] = useState(false);
    const [deciding, setDeciding] = useState<"approve" | "deny" | null>(null);
    const [error, setError] = useState("");
    const endRef = useRef<HTMLDivElement | null>(null);
    const deadline = assistant.effective_answer_deadline_seconds;
    const busy = sending || deciding !== null;

    useEffect(() => {
        endRef.current?.scrollIntoView?.({ block: "end" });
    }, [messages.length, pending]);

    // A conversa de teste não é lida de novo do servidor: quando a ação
    // vence, o servidor nega sozinho e a tela só tira o pedido.
    useEffect(() => {
        if (!pending) return undefined;
        const wait = Date.parse(pending.expires_at) - Date.now();
        if (!Number.isFinite(wait) || wait > 2_000_000_000) return undefined;
        const timer = window.setTimeout(() => {
            setPending(null);
            setError("A ação venceu sem resposta e foi negada.");
        }, Math.max(wait, 0));
        return () => window.clearTimeout(timer);
    }, [pending]);

    const ask = async () => {
        const text = question.trim();
        if (!text || busy || pending) return;
        setSending(true);
        setError("");
        try {
            const result = await baboonAssistantsApi.askDraft(assistant.id, { question: text, conversation_id: conversationId }, deadline);
            setConversationId(result.conversation.id);
            setMessages((current) => [...current, localQuestion(text), result.message]);
            setPending(result.pending_action);
            setQuestion("");
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível obter a resposta."));
        } finally {
            setSending(false);
        }
    };

    const decide = async (approve: boolean) => {
        if (conversationId === null || deciding) return;
        setDeciding(approve ? "approve" : "deny");
        setError("");
        try {
            const result = await baboonAssistantsApi.decideDraft(conversationId, { approve }, deadline);
            setMessages((current) => [...current, result.message]);
            setPending(result.pending_action);
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível registrar a decisão."));
            // 409: a ação já venceu ou já foi decidida.
            if (getApiErrorStatus(err) === 409) setPending(null);
        } finally {
            setDeciding(null);
        }
    };

    const restart = () => {
        setMessages([]);
        setConversationId(null);
        setPending(null);
        setError("");
    };

    const submit = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        void ask();
    };

    const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            void ask();
        }
    };

    return (
        <AssistantFormDialog
            wide
            idPrefix="assistant-draft-test"
            eyebrow="Testar rascunho"
            title={assistant.name}
            description="Conversa com o rascunho, sem publicar. Quem conversa continua usando a versão publicada."
            icon={<FlaskConical size={20} strokeWidth={1.8} />}
            busy={busy}
            onClose={onClose}
        >
            <div className="assistant-draft-test__messages" aria-live="polite" aria-busy={busy}>
                {messages.length === 0 && !sending ? (
                    <EmptyState
                        compact
                        icon={<FlaskConical size={20} strokeWidth={1.8} />}
                        title="Faça uma pergunta de teste"
                        description="Usa o provedor, as fontes, as instruções e o Pode agir do rascunho."
                    />
                ) : (
                    <ol className="assistant-message-list">
                        {messages.map((message) => <MessageBubble key={message.id} message={message} />)}
                        {sending && (
                            <li className="assistant-message assistant-message--assistant assistant-message--pending" role="status">
                                <span className="assistant-message__author">Assistente</span>
                                <p className="assistant-message__content">Escrevendo a resposta…</p>
                            </li>
                        )}
                    </ol>
                )}
                {pending && <PendingActionCard action={pending} deciding={deciding} onDecide={(approve) => void decide(approve)} />}
                <div ref={endRef} />
            </div>
            {error && <FeedbackBanner tone="error" title="Teste não concluído" message={error} onDismiss={() => setError("")} />}
            <form className="assistant-chat__composer" onSubmit={submit}>
                <TextAreaField
                    id="assistant-draft-test-question"
                    label="Pergunta de teste"
                    labelHidden
                    placeholder={pending ? "Aprove ou negue a ação acima para continuar." : "Escreva a pergunta. Enter envia; Shift+Enter quebra a linha."}
                    rows={2}
                    maxLength={QUESTION_LIMIT}
                    value={question}
                    disabled={busy || pending !== null}
                    onChange={(event) => setQuestion(event.target.value)}
                    onKeyDown={onKeyDown}
                />
                <Button type="submit" variant="primary" busy={sending} loadingLabel="Enviando" disabled={!question.trim() || deciding !== null || pending !== null}>
                    <Send size={15} aria-hidden="true" />Enviar
                </Button>
            </form>
            <footer className="mcp-dialog__actions ui-modal-footer">
                <Button variant="ghost" onClick={restart} disabled={busy || messages.length === 0}>Começar de novo</Button>
                <Button variant="secondary" onClick={onClose} disabled={busy}>Fechar</Button>
            </footer>
        </AssistantFormDialog>
    );
}
