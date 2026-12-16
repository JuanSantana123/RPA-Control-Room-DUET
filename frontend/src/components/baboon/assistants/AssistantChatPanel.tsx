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
// ============================================================

import { Bot, Download, MessageSquarePlus, MessagesSquare, RefreshCw, Send, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AssistantPublicItem, ConversationDetail, MessageFile, MessageItem } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { downloadBlob } from "../../../utils/browserDownload";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import { TextAreaField } from "../../ui/TextAreaField";
import { formatAssistantDate } from "./assistantFormat";
import AssistantPicker from "./AssistantPicker";
import { readRecentAssistants, rememberRecentAssistant } from "./assistantRecents";

const QUESTION_LIMIT = 4000;
const collator = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

function answeredByText(item: AssistantPublicItem): string {
    return item.answered_by === "source_code"
        ? "Quem responde: o código da fonte"
        : "Quem responde: a IA do Lion";
}

function MessageBubble({
    message,
    onDownload,
    downloading,
}: {
    message: MessageItem;
    onDownload: (file: MessageFile) => void;
    downloading: number | null;
}) {
    const mine = message.role === "user";
    return (
        <li className={`assistant-message assistant-message--${mine ? "user" : "assistant"}`}>
            <span className="assistant-message__author">{mine ? "Você" : "Assistente"}</span>
            <p className="assistant-message__content">{message.content}</p>
            {message.notices.length > 0 && (
                <ul className="assistant-message__notices" aria-label="Avisos">
                    {message.notices.map((notice, index) => (
                        <li key={`${message.id}-notice-${index}`}>{notice}</li>
                    ))}
                </ul>
            )}
            {message.files.length > 0 && (
                <div className="assistant-message__files">
                    <span>Arquivos citados</span>
                    <ul>
                        {message.files.map((file) => (
                            <li key={file.id}>
                                <Button
                                    variant="secondary"
                                    size="sm"
                                    busy={downloading === file.id}
                                    loadingLabel="Baixando"
                                    onClick={() => onDownload(file)}
                                >
                                    <Download size={14} aria-hidden="true" />
                                    <span className="assistant-message__file-name" title={file.name}>{file.name}</span>
                                </Button>
                            </li>
                        ))}
                    </ul>
                </div>
            )}
            {message.created_at && (
                <time className="assistant-message__time" dateTime={message.created_at}>
                    {formatAssistantDate(message.created_at)}
                </time>
            )}
        </li>
    );
}

export default function AssistantChatPanel() {
    const { confirm, notify } = useInteraction();
    const assistants = useMcpResource(baboonAssistantsApi.listAvailable, {
        enabled: true,
        errorMessage: "Não foi possível carregar os assistentes.",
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
    const [conversationError, setConversationError] = useState("");
    const [openingId, setOpeningId] = useState<number | null>(null);
    const [question, setQuestion] = useState("");
    const [sending, setSending] = useState(false);
    const [askError, setAskError] = useState("");
    const [pendingQuestion, setPendingQuestion] = useState("");
    const [downloading, setDownloading] = useState<number | null>(null);
    const [downloadError, setDownloadError] = useState("");
    const endRef = useRef<HTMLDivElement | null>(null);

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
    }, [conversation?.messages.length, pendingQuestion]);

    const openConversation = async (conversationId: number) => {
        setOpeningId(conversationId);
        setConversationError("");
        try {
            setConversation(await baboonAssistantsApi.getConversation(conversationId));
            setAskError("");
        } catch (err) {
            setConversationError(getApiErrorMessage(err, "Não foi possível abrir a conversa."));
        } finally {
            setOpeningId(null);
        }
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

    const ask = async () => {
        const text = question.trim();
        if (!text || sending || selectedId === null) return;
        setSending(true);
        setAskError("");
        setPendingQuestion(text);
        try {
            const result = await baboonAssistantsApi.ask(selectedId, {
                question: text,
                conversation_id: conversation?.id ?? null,
            }, selected?.answer_deadline_seconds);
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
            setAskError(getApiErrorMessage(err, "Não foi possível obter a resposta."));
        } finally {
            setPendingQuestion("");
            setSending(false);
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
                    title="Nenhum assistente disponível"
                    description="Ainda não há assistente publicado para o seu perfil. Fale com o administrador do Lion."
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
                    title="Assistentes"
                    description={assistants.loading && available.length === 0 ? "Carregando…" : `${available.length} disponíve${available.length === 1 ? "l" : "is"}`}
                    icon={<Bot size={18} strokeWidth={1.8} />}
                />
                {assistants.error && (
                    <FeedbackBanner
                        tone="error"
                        title="Assistentes desatualizados"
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
                    title={selected?.name ?? "Assistente"}
                    icon={<Bot size={18} strokeWidth={1.8} />}
                />
                {selected && <p className="assistant-chat__answered">{answeredByText(selected)}</p>}
                {selected?.description && <p className="assistant-chat__description">{selected.description}</p>}
                <Button
                    variant="primary"
                    size="sm"
                    disabled={selectedId === null || sending}
                    onClick={() => { setConversation(null); setAskError(""); }}
                >
                    <MessageSquarePlus size={15} aria-hidden="true" />Nova conversa
                </Button>
                <h3 className="assistant-chat__label">Conversas com este assistente</h3>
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
                        : "Respostas baseadas nas fontes do assistente. Confira os arquivos citados."}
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
                            description="O assistente busca nas fontes dele e responde citando os arquivos."
                        />
                    ) : (
                        <ol className="assistant-message-list">
                            {messages.map((message) => (
                                <MessageBubble key={message.id} message={message} onDownload={(file) => void download(file)} downloading={downloading} />
                            ))}
                            {pendingQuestion && (
                                <>
                                    <li className="assistant-message assistant-message--user">
                                        <span className="assistant-message__author">Você</span>
                                        <p className="assistant-message__content">{pendingQuestion}</p>
                                    </li>
                                    <li className="assistant-message assistant-message--assistant assistant-message--pending" role="status">
                                        <span className="assistant-message__author">Assistente</span>
                                        <p className="assistant-message__content">
                                            {selected?.answered_by === "source_code" ? "A fonte está preparando a resposta…" : "Buscando nas fontes e escrevendo a resposta…"}
                                        </p>
                                    </li>
                                </>
                            )}
                        </ol>
                    )}
                    <div ref={endRef} />
                </div>

                {askError && (
                    <FeedbackBanner
                        tone="error"
                        title="Pergunta sem resposta"
                        message={askError}
                        action={{ label: "Tentar de novo", onClick: ask, busy: sending }}
                        onDismiss={() => setAskError("")}
                    />
                )}

                <form className="assistant-chat__composer" onSubmit={submit}>
                    <TextAreaField
                        id="assistant-chat-question"
                        label="Sua pergunta"
                        labelHidden
                        placeholder="Escreva sua pergunta. Enter envia; Shift+Enter quebra a linha."
                        rows={3}
                        maxLength={QUESTION_LIMIT}
                        value={question}
                        disabled={sending || selectedId === null}
                        onChange={(event) => setQuestion(event.target.value)}
                        onKeyDown={onQuestionKeyDown}
                    />
                    <Button
                        type="submit"
                        variant="primary"
                        busy={sending}
                        loadingLabel="Enviando"
                        disabled={!question.trim() || selectedId === null}
                    >
                        <Send size={15} aria-hidden="true" />Enviar
                    </Button>
                </form>
            </section>
        </div>
    );
}
