// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "CONVERSAR"
// ============================================================
//
// Somente Assistants:use. A pessoa escolhe um assistente
// publicado para o perfil dela, conversa e baixa os arquivos
// citados nas respostas.
//
// - O acesso é conferido pelo servidor a cada pergunta e a cada
//   download; aqui só exibimos o que a API devolveu.
// - Todo texto da IA e das fontes é exibido como texto simples.
// - Avisos de fonte indisponível aparecem junto da resposta.
// - Três colunas: assistentes por pasta (pastas dentro de pastas,
//   busca e recentes), o assistente escolhido com as conversas dele
//   e a conversa aberta. Abaixo de 1100 px as colunas empilham.
// - Cada assistente diz quem escreve a resposta: a IA do Lion ou o
//   código da fonte.
// - Assistente que age: a ação espera Aprovar ou Negar. Enquanto
//   espera, não dá para perguntar de novo. Se a ação já venceu ou
//   já foi decidida (409), recarregamos a conversa do servidor.
// - Com a chave "Telas novas de Agentes": anexos privados por pedido
//   (clipe ao lado da pergunta), "Guardar numa base" e as perguntas
//   prontas do agente na conversa vazia (um clique envia).
// ============================================================

import { MessageSquarePlus, MessagesSquare, PencilLine, RefreshCw, Send, Square, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useChatAttachments } from "../../../hooks/baboon/useChatAttachments";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { useRunCancel } from "../../../hooks/baboon/useRunCancel";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AssistantPublicItem, ConversationDetail, MessageAttachment, MessageFile } from "../../../types/baboonAssistants";
import { getApiErrorMessage, getApiErrorStatus } from "../../../utils/apiErrors";
import { downloadBlob } from "../../../utils/browserDownload";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import { AgentIcon } from "./agentIcons";
import { AttachButton, IncorporateDialog, PendingAttachments } from "./AssistantChatAttachments";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatAssistantDate } from "./assistantFormat";
import { MessageBubble, PendingActionCard } from "./AssistantMessageParts";
import AssistantPicker from "./AssistantPicker";
import { readRecentAssistants, rememberRecentAssistant } from "./assistantRecents";

const QUESTION_LIMIT = 4000;
const collator = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

function answeredByText(item: AssistantPublicItem): string {
    return item.answered_by === "source_code"
        ? "Quem responde: o código da fonte"
        : "Quem responde: a IA do Lion";
}

export default function AssistantChatPanel({ newScreens = false }: { newScreens?: boolean }) {
    const { confirm, notify } = useInteraction();
    const assistants = useMcpResource(baboonAssistantsApi.listAvailable, {
        enabled: true,
        errorMessage: "Não foi possível carregar os agentes.",
    });
    const [assistantId, setAssistantId] = useState<number | null>(null);
    const [recentIds, setRecentIds] = useState<number[]>(readRecentAssistants);
    const available = useMemo(() => [...(assistants.data ?? [])].sort((a, b) => {
        const byPath = collator.compare(a.folder_path.join("\u0000"), b.folder_path.join("\u0000"));
        return byPath || collator.compare(a.name, b.name);
    }), [assistants.data]);
    // Sem escolha ainda: o último assistente usado neste navegador, ou o primeiro.
    const selectedId = [assistantId, ...recentIds].find((id) => id !== null && available.some((item) => item.id === id))
        ?? available[0]?.id
        ?? null;
    const selected = available.find((item) => item.id === selectedId) ?? null;

    const loadConversations = useCallback(
        (signal: AbortSignal) => (selectedId === null ? Promise.resolve([]) : baboonAssistantsApi.listConversations(selectedId, signal)),
        [selectedId],
    );
    const conversations = useMcpResource(loadConversations, {
        enabled: selectedId !== null,
        errorMessage: "Não foi possível carregar as conversas.",
    });

    const [conversation, setConversation] = useState<ConversationDetail | null>(null);
    // Conversa sendo renomeada: id e o nome digitado (ainda não salvo).
    const [renaming, setRenaming] = useState<{ id: number; title: string } | null>(null);
    const [conversationError, setConversationError] = useState("");
    const [openingId, setOpeningId] = useState<number | null>(null);
    const [question, setQuestion] = useState("");
    const [sending, setSending] = useState(false);
    const [askError, setAskError] = useState("");
    const [pendingQuestion, setPendingQuestion] = useState("");
    const [downloading, setDownloading] = useState<number | null>(null);
    const [downloadError, setDownloadError] = useState("");
    const [deciding, setDeciding] = useState<"approve" | "deny" | null>(null);
    const [decisionError, setDecisionError] = useState("");
    const [incorporating, setIncorporating] = useState<MessageAttachment | null>(null);
    const endRef = useRef<HTMLDivElement | null>(null);
    const attachments = useChatAttachments(selectedId, false, newScreens);
    const run = useRunCancel();

    // Trocar de assistente começa uma conversa nova.
    useEffect(() => {
        const reset = window.setTimeout(() => {
            setConversation(null);
            setConversationError("");
            setAskError("");
        }, 0);
        return () => window.clearTimeout(reset);
    }, [selectedId]);

    useEffect(() => {
        endRef.current?.scrollIntoView?.({ block: "end" });
    }, [conversation?.messages.length, pendingQuestion, conversation?.pending_action]);

    const pendingAction = conversation?.pending_action ?? null;

    // Uma única releitura por pedido, quando ele vence: o servidor nega
    // sozinho ao ler a conversa. Se o relógio deste computador estiver
    // adiantado e o pedido ainda valer, não lemos de novo em seguida.
    const openId = conversation?.id ?? null;
    const expiresAt = pendingAction?.expires_at ?? null;
    const refetchedFor = useRef("");
    useEffect(() => {
        if (openId === null || expiresAt === null) return undefined;
        const key = `${openId}:${expiresAt}`;
        if (refetchedFor.current === key) return undefined;
        const wait = Date.parse(expiresAt) - Date.now() + 1500;
        if (!Number.isFinite(wait) || wait > 2_000_000_000) return undefined;
        const timer = window.setTimeout(() => {
            refetchedFor.current = key;
            baboonAssistantsApi.getConversation(openId)
                .then((detail) => setConversation((current) => (current?.id === openId ? detail : current)))
                .catch(() => undefined);
        }, Math.max(wait, 0));
        return () => window.clearTimeout(timer);
    }, [openId, expiresAt]);

    const openConversation = async (conversationId: number) => {
        setOpeningId(conversationId);
        setConversationError("");
        try {
            setConversation(await baboonAssistantsApi.getConversation(conversationId));
            setAskError("");
            setDecisionError("");
        } catch (err) {
            setConversationError(getApiErrorMessage(err, "Não foi possível abrir a conversa."));
        } finally {
            setOpeningId(null);
        }
    };

    const saveConversationTitle = async () => {
        if (!renaming) return;
        const saved = await baboonAssistantsApi.renameConversation(renaming.id, { title: renaming.title.trim() });
        conversations.replace((current) => (current ?? []).map((item) => (item.id === saved.id ? { ...item, title: saved.title } : item)));
        setConversation((current) => (current?.id === saved.id ? { ...current, title: saved.title } : current));
        setRenaming(null);
        notify({ title: "Conversa renomeada", tone: "success" });
    };

    const removeConversation = async (conversationId: number, title: string) => {
        const accepted = await confirm({
            title: "Apagar conversa?",
            description: `A conversa "${title}" e as respostas dela serão apagadas. Não há como recuperar.`,
            confirmLabel: "Apagar conversa",
            tone: "danger",
        });
        if (!accepted) return;
        try {
            await baboonAssistantsApi.deleteConversation(conversationId);
            conversations.replace((current) => (current ?? []).filter((item) => item.id !== conversationId));
            if (conversation?.id === conversationId) setConversation(null);
            notify({ title: "Conversa apagada", tone: "success" });
        } catch (err) {
            notify({ title: "Conversa não apagada", message: getApiErrorMessage(err, "Tente de novo."), tone: "danger" });
        }
    };

    const ask = async (prompt?: string) => {
        const text = (prompt ?? question).trim();
        if (!text || sending || attachments.uploading || selectedId === null || pendingAction) return;
        setSending(true);
        setAskError("");
        setPendingQuestion(text);
        const runKey = run.start();
        try {
            const attachmentIds = attachments.items.map((item) => item.id);
            const result = await baboonAssistantsApi.ask(selectedId, {
                question: text,
                conversation_id: conversation?.id ?? null,
                run_key: runKey,
                ...(attachmentIds.length ? { attachment_ids: attachmentIds } : {}),
            }, selected?.answer_deadline_seconds);
            attachments.sent();
            // A resposta traz a pergunta já gravada; recarregamos a conversa
            // para mostrar as duas mensagens na ordem do servidor.
            const detail = await baboonAssistantsApi.getConversation(result.conversation.id);
            setConversation(detail);
            setQuestion("");
            conversations.replace((current) => {
                const others = (current ?? []).filter((item) => item.id !== result.conversation.id);
                return [result.conversation, ...others];
            });
        } catch (err) {
            if (run.finish() && getApiErrorStatus(err) === 409) {
                notify({ title: "Pergunta cancelada", message: "O texto continua na caixa, se quiser enviar de novo.", tone: "info" });
            } else {
                setAskError(getApiErrorMessage(err, "Não foi possível obter a resposta."));
            }
        } finally {
            run.finish();
            setPendingQuestion("");
            setSending(false);
        }
    };

    const decide = async (approve: boolean) => {
        if (!conversation || deciding) return;
        const conversationId = conversation.id;
        setDeciding(approve ? "approve" : "deny");
        setDecisionError("");
        try {
            const result = await baboonAssistantsApi.decide(conversationId, { approve }, selected?.answer_deadline_seconds);
            setConversation(await baboonAssistantsApi.getConversation(conversationId));
            conversations.replace((current) => {
                const others = (current ?? []).filter((item) => item.id !== result.conversation.id);
                return [result.conversation, ...others];
            });
        } catch (err) {
            setDecisionError(getApiErrorMessage(err, "Não foi possível registrar a decisão."));
            // 409: a ação já venceu ou já foi decidida. Mostra o estado do servidor.
            if (getApiErrorStatus(err) === 409) {
                try {
                    setConversation(await baboonAssistantsApi.getConversation(conversationId));
                } catch {
                    // A mensagem de erro já está na tela.
                }
            }
        } finally {
            setDeciding(null);
        }
    };

    const submit = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        void ask();
    };

    const onQuestionKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            void ask();
        }
    };

    const chooseAssistant = (id: number) => {
        setAssistantId(id);
        setRecentIds(rememberRecentAssistant(id));
    };

    const download = async (file: MessageFile) => {
        setDownloading(file.id);
        setDownloadError("");
        try {
            const result = await baboonAssistantsApi.downloadFile(file.id, file.name);
            downloadBlob(result.blob, result.name);
        } catch (err) {
            setDownloadError(getApiErrorMessage(err, "Não foi possível baixar o arquivo."));
        } finally {
            setDownloading(null);
        }
    };

    const downloadAttachment = async (attachment: MessageAttachment) => {
        setDownloadError("");
        try {
            const result = await baboonAssistantsApi.downloadAttachment(attachment.id, attachment.name);
            downloadBlob(result.blob, result.name);
        } catch (err) {
            setDownloadError(getApiErrorMessage(err, "Não foi possível baixar o anexo."));
        }
    };

    if (!assistants.loading && !assistants.error && available.length === 0) {
        return (
            <section className="mcp-panel" aria-labelledby="assistant-chat-empty-title">
                <PanelHeader
                    titleId="assistant-chat-empty-title"
                    title="Conversar"
                    icon={<MessagesSquare size={18} strokeWidth={1.8} />}
                />
                <EmptyState
                    compact
                    icon={<MessagesSquare size={20} strokeWidth={1.8} />}
                    title="Nenhum agente disponível"
                    description="Ainda não há agente publicado para o seu perfil. Fale com o administrador do Lion."
                    action={(
                        <Button variant="secondary" size="sm" onClick={() => void assistants.reload()}>
                            <RefreshCw size={15} aria-hidden="true" />Atualizar
                        </Button>
                    )}
                />
            </section>
        );
    }

    const messages = conversation?.messages ?? [];
    const conversationList = conversations.data ?? [];

    return (
        <div className="assistant-chat">
            <aside className="mcp-panel assistant-chat__picker" aria-labelledby="assistant-chat-picker-title">
                <PanelHeader
                    titleId="assistant-chat-picker-title"
                    title="Agentes"
                    description={assistants.loading && available.length === 0 ? "Carregando…" : `${available.length} disponíve${available.length === 1 ? "l" : "is"}`}
                    icon={<AgentIcon name={null} size={18} />}
                />
                {assistants.error && (
                    <FeedbackBanner
                        tone="error"
                        title="Agentes desatualizados"
                        message={assistants.error}
                        action={{ label: "Tentar de novo", onClick: assistants.reload, busy: assistants.loading }}
                    />
                )}
                {available.length > 0 && (
                    <AssistantPicker
                        assistants={available}
                        selectedId={selectedId}
                        recentIds={recentIds}
                        disabled={sending}
                        onSelect={chooseAssistant}
                    />
                )}
            </aside>

            <section className="mcp-panel assistant-chat__sidebar" aria-labelledby="assistant-chat-list-title">
                {selected && (
                    <p className="assistant-chat__path">
                        {selected.folder_path.length ? selected.folder_path.join(" / ") : "Sem pasta"}
                    </p>
                )}
                <PanelHeader
                    titleId="assistant-chat-list-title"
                    title={selected?.name ?? "Agente"}
                    icon={<AgentIcon name={selected?.icon} size={18} />}
                />
                {selected && <p className="assistant-chat__answered">{answeredByText(selected)}</p>}
                {selected?.description && <p className="assistant-chat__description">{selected.description}</p>}
                <Button
                    variant="primary"
                    size="sm"
                    disabled={selectedId === null || sending}
                    onClick={() => { setConversation(null); setAskError(""); setDecisionError(""); }}
                >
                    <MessageSquarePlus size={15} aria-hidden="true" />Nova conversa
                </Button>
                <h3 className="assistant-chat__label">Conversas com este agente</h3>
                {conversations.error && (
                    <FeedbackBanner
                        tone="error"
                        title="Conversas desatualizadas"
                        message={conversations.error}
                        action={{ label: "Tentar de novo", onClick: conversations.reload, busy: conversations.loading }}
                    />
                )}
                {!conversations.loading && conversationList.length === 0 ? (
                    <p className="assistant-chat__hint">Nenhuma conversa ainda. Faça a primeira pergunta.</p>
                ) : (
                    <ul className="assistant-conversation-list" aria-busy={conversations.loading}>
                        {conversationList.map((item) => (
                            <li key={item.id} className={`assistant-conversation${conversation?.id === item.id ? " is-active" : ""}`}>
                                <button
                                    type="button"
                                    className="assistant-conversation__open"
                                    aria-current={conversation?.id === item.id ? "true" : undefined}
                                    disabled={sending || openingId !== null}
                                    onClick={() => void openConversation(item.id)}
                                >
                                    <strong>{item.title}</strong>
                                    <small>{formatAssistantDate(item.updated_at)}</small>
                                </button>
                                <IconButton
                                    label={`Renomear conversa ${item.title}`}
                                    icon={<PencilLine size={15} aria-hidden="true" />}
                                    disabled={sending}
                                    onClick={() => setRenaming({ id: item.id, title: item.title })}
                                />
                                <IconButton
                                    label={`Apagar conversa ${item.title}`}
                                    icon={<Trash2 size={15} aria-hidden="true" />}
                                    disabled={sending}
                                    onClick={() => void removeConversation(item.id, item.title)}
                                />
                            </li>
                        ))}
                    </ul>
                )}
            </section>

            <section className="mcp-panel assistant-chat__main" aria-labelledby="assistant-chat-title">
                <PanelHeader
                    titleId="assistant-chat-title"
                    title={conversation?.title ?? (selected ? `Nova conversa com ${selected.name}` : "Conversa")}
                    description={selected?.answered_by === "source_code"
                        ? "Respostas escritas pelo código da fonte. Confira os arquivos indicados."
                        : "Respostas baseadas nas fontes do agente. Confira os arquivos citados."}
                    icon={<MessagesSquare size={18} strokeWidth={1.8} />}
                />
                {conversationError && (
                    <FeedbackBanner tone="error" title="Conversa não aberta" message={conversationError} onDismiss={() => setConversationError("")} />
                )}
                {downloadError && (
                    <FeedbackBanner tone="error" title="Download não concluído" message={downloadError} onDismiss={() => setDownloadError("")} />
                )}

                <div className="assistant-chat__messages" aria-live="polite" aria-busy={sending || openingId !== null}>
                    {messages.length === 0 && !pendingQuestion ? (
                        <EmptyState
                            fill
                            icon={<MessagesSquare size={20} strokeWidth={1.8} />}
                            title="Faça uma pergunta"
                            description="O agente busca nas fontes dele e responde citando os arquivos."
                            action={newScreens && (selected?.starter_prompts ?? []).length > 0 ? (
                                <ul className="assistant-starters" aria-label="Perguntas prontas">
                                    {(selected?.starter_prompts ?? []).map((prompt) => (
                                        <li key={prompt}>
                                            <Button
                                                variant="secondary"
                                                size="sm"
                                                disabled={sending || attachments.uploading || pendingAction !== null}
                                                onClick={() => void ask(prompt)}
                                            >
                                                {prompt}
                                            </Button>
                                        </li>
                                    ))}
                                </ul>
                            ) : undefined}
                        />
                    ) : (
                        <ol className="assistant-message-list">
                            {messages.map((message) => (
                                <MessageBubble
                                    key={message.id}
                                    message={message}
                                    onDownload={(file) => void download(file)}
                                    downloading={downloading}
                                    onDownloadAttachment={(attachment) => void downloadAttachment(attachment)}
                                    onIncorporate={newScreens ? setIncorporating : undefined}
                                />
                            ))}
                            {pendingQuestion && (
                                <>
                                    <li className="assistant-message assistant-message--user">
                                        <span className="assistant-message__author">Você</span>
                                        <p className="assistant-message__content">{pendingQuestion}</p>
                                    </li>
                                    <li className="assistant-message assistant-message--assistant assistant-message--pending" role="status">
                                        <span className="assistant-message__author">Agente</span>
                                        <p className="assistant-message__content">
                                            {selected?.answered_by === "source_code" ? "A fonte está preparando a resposta…" : "Buscando nas fontes e escrevendo a resposta…"}
                                        </p>
                                    </li>
                                </>
                            )}
                        </ol>
                    )}
                    {pendingAction && (
                        <PendingActionCard action={pendingAction} deciding={deciding} onDecide={(approve) => void decide(approve)} />
                    )}
                    <div ref={endRef} />
                </div>

                {decisionError && (
                    <FeedbackBanner tone="error" title="Decisão não registrada" message={decisionError} onDismiss={() => setDecisionError("")} />
                )}

                {askError && (
                    <FeedbackBanner
                        tone="error"
                        title="Pergunta sem resposta"
                        message={askError}
                        action={{ label: "Tentar de novo", onClick: () => void ask(), busy: sending }}
                        onDismiss={() => setAskError("")}
                    />
                )}

                {newScreens && <PendingAttachments state={attachments} disabled={sending} />}
                <form className="assistant-chat__composer" onSubmit={submit}>
                    {newScreens && (
                        <AttachButton
                            id="assistant-chat-attach"
                            uploading={attachments.uploading}
                            disabled={sending || selectedId === null || pendingAction !== null || deciding !== null}
                            onFiles={(files) => void attachments.upload(files)}
                        />
                    )}
                    <TextAreaField
                        id="assistant-chat-question"
                        label="Sua pergunta"
                        labelHidden
                        placeholder={pendingAction
                            ? "Aprove ou negue a ação acima para continuar."
                            : "Escreva sua pergunta. Enter envia; Shift+Enter quebra a linha."}
                        rows={3}
                        maxLength={QUESTION_LIMIT}
                        value={question}
                        disabled={sending || selectedId === null || pendingAction !== null || deciding !== null}
                        onChange={(event) => setQuestion(event.target.value)}
                        onKeyDown={onQuestionKeyDown}
                    />
                    <Button
                        type="submit"
                        variant="primary"
                        busy={sending}
                        loadingLabel="Enviando"
                        disabled={!question.trim() || attachments.uploading || selectedId === null || pendingAction !== null || deciding !== null}
                    >
                        <Send size={15} aria-hidden="true" />Enviar
                    </Button>
                    {newScreens && sending && (
                        <Button variant="danger" busy={run.canceling} loadingLabel="Cancelando" onClick={() => void run.cancel()}>
                            <Square size={14} aria-hidden="true" />Cancelar
                        </Button>
                    )}
                </form>
            </section>

            {incorporating && (
                <IncorporateDialog
                    attachment={incorporating}
                    onClose={() => setIncorporating(null)}
                    onDone={(baseName) => {
                        setIncorporating(null);
                        notify({ title: "Anexo guardado", message: `Ele entra na base "${baseName}" depois de processado.`, tone: "success" });
                    }}
                />
            )}

            {renaming && (
                <AssistantFormDialog
                    idPrefix="conversation-rename"
                    eyebrow="Conversa"
                    title="Renomear conversa"
                    description="Só você vê suas conversas. O nome novo aparece na lista ao lado."
                    icon={<PencilLine size={20} strokeWidth={1.8} />}
                    submitLabel="Salvar nome"
                    errorTitle="Nome não salvo"
                    submitDisabled={!renaming.title.trim()}
                    onSubmit={saveConversationTitle}
                    onClose={() => setRenaming(null)}
                >
                    <TextField
                        id="conversation-rename-title"
                        label="Nome da conversa"
                        maxLength={120}
                        required
                        autoFocus
                        value={renaming.title}
                        onChange={(event) => setRenaming((current) => (current ? { ...current, title: event.target.value } : current))}
                    />
                </AssistantFormDialog>
            )}
        </div>
    );
}
