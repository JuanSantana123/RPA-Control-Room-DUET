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
// - Três áreas: agente e histórico por período à esquerda, a conversa
//   no centro e "Detalhes" à direita, fechado até a pessoa abrir.
//   No estreito as áreas empilham.
// - As sugestões da conversa vazia só preenchem a caixa; quem envia é
//   a pessoa.
// - Assistente que age: a ação espera Aprovar ou Negar. Enquanto
//   espera, não dá para perguntar de novo. Se a ação já venceu ou
//   já foi decidida (409), recarregamos a conversa do servidor.
// - Com a chave "Telas novas de Agentes": anexos privados por pedido
//   (clipe na caixa da pergunta), "Guardar numa base" e as perguntas
//   prontas do agente na conversa vazia.
// ============================================================

import { ArrowUp, BookOpen, ChevronDown, MessageCircle, MessagesSquare, PanelRight, PencilLine, RefreshCw, Search, Square, Wrench } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useChatAttachments } from "../../../hooks/baboon/useChatAttachments";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { useRunCancel } from "../../../hooks/baboon/useRunCancel";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { ConversationDetail, MessageAttachment, MessageFile } from "../../../types/baboonAssistants";
import { getApiErrorMessage, getApiErrorStatus } from "../../../utils/apiErrors";
import { downloadBlob } from "../../../utils/browserDownload";
import { ProductMark } from "../../brand/ProductMark";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import { AgentActionMenu } from "./agentUi";
import { AttachButton, IncorporateDialog, PendingAttachments } from "./AssistantChatAttachments";
import AssistantChatDetails from "./AssistantChatDetails";
import AssistantChatSidebar from "./AssistantChatSidebar";
import AssistantFormDialog from "./AssistantFormDialog";
import { MessageBubble, PendingActionCard } from "./AssistantMessageParts";
import McpServerIcon from "./McpServerIcon";
import { readRecentAssistants, rememberRecentAssistant } from "./assistantRecents";
import { chatSuggestions, toolChoices, type ChatSuggestion } from "./chatSuggestions";
import { t } from "../../../i18n/index.ts";

const QUESTION_LIMIT = 4000;
const collator = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

const DETAILS_ID = "assistant-chat-details";

const SUGGESTION_ICONS = { knowledge: BookOpen, source: Search, mcp: Wrench, general: MessageCircle } as const;

function SuggestionIcon({ kind }: { kind: ChatSuggestion["kind"] }) {
    const Icon = SUGGESTION_ICONS[kind];
    return <Icon size={18} aria-hidden="true" />;
}

export default function AssistantChatPanel({ newScreens = false }: { newScreens?: boolean }) {
    const { confirm, notify } = useInteraction();
    const assistants = useMcpResource(baboonAssistantsApi.listAvailable, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os agentes."),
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
        errorMessage: t("Não foi possível carregar as conversas."),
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
    const [detailsOpen, setDetailsOpen] = useState(false);
    const endRef = useRef<HTMLDivElement | null>(null);
    const questionRef = useRef<HTMLTextAreaElement | null>(null);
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
        // Conversa vazia não rola a página.
        if (conversation?.messages.length || pendingQuestion) endRef.current?.scrollIntoView?.({ block: "end" });
    }, [conversation?.messages.length, pendingQuestion, conversation?.pending_action]);

    const pendingAction = conversation?.pending_action ?? null;
    const blocked = sending || selectedId === null || pendingAction !== null || deciding !== null;
    const tools = toolChoices(selected);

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
            setConversationError(getApiErrorMessage(err, t("Não foi possível abrir a conversa.")));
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
        notify({ title: t("Conversa renomeada"), tone: "success" });
    };

    const removeConversation = async (conversationId: number, title: string) => {
        const accepted = await confirm({
            title: t("Apagar conversa?"),
            description: t("A conversa \"{title}\" e as respostas dela serão apagadas. Não há como recuperar.", { title }),
            confirmLabel: t("Apagar conversa"),
            tone: "danger",
        });
        if (!accepted) return;
        try {
            await baboonAssistantsApi.deleteConversation(conversationId);
            conversations.replace((current) => (current ?? []).filter((item) => item.id !== conversationId));
            if (conversation?.id === conversationId) setConversation(null);
            notify({ title: t("Conversa apagada"), tone: "success" });
        } catch (err) {
            notify({ title: t("Conversa não apagada"), message: getApiErrorMessage(err, t("Tente de novo.")), tone: "danger" });
        }
    };

    const ask = async () => {
        const text = question.trim();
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
                notify({ title: t("Pergunta cancelada"), message: t("O texto continua na caixa, se quiser enviar de novo."), tone: "info" });
            } else {
                setAskError(getApiErrorMessage(err, t("Não foi possível obter a resposta.")));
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
            setDecisionError(getApiErrorMessage(err, t("Não foi possível registrar a decisão.")));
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

    const fillQuestion = (suggestion: string) => {
        // O que a pessoa já escreveu não se perde; outra sugestão é trocada.
        const draft = question.trim();
        const replaceable = !draft || [...chatSuggestions(selected, newScreens), ...tools].some((item) => item.text.trim() === draft);
        const text = replaceable ? suggestion : `${question.trimEnd()}\n${suggestion}`.slice(0, QUESTION_LIMIT);
        setQuestion(text);
        // A caixa recebe o foco com o cursor no fim, depois de o texto entrar.
        window.setTimeout(() => {
            questionRef.current?.focus();
            questionRef.current?.setSelectionRange(text.length, text.length);
        }, 0);
    };

    const startConversation = () => {
        setConversation(null);
        setConversationError("");
        setAskError("");
        setDecisionError("");
        questionRef.current?.focus();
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
            setDownloadError(getApiErrorMessage(err, t("Não foi possível baixar o arquivo.")));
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
            setDownloadError(getApiErrorMessage(err, t("Não foi possível baixar o anexo.")));
        }
    };

    if (!assistants.loading && !assistants.error && available.length === 0) {
        return (
            <section className="mcp-panel" aria-labelledby="assistant-chat-empty-title">
                <PanelHeader
                    titleId="assistant-chat-empty-title"
                    title={t("Conversar")}
                    icon={<MessagesSquare size={18} strokeWidth={1.8} />}
                />
                <EmptyState
                    compact
                    icon={<MessagesSquare size={20} strokeWidth={1.8} />}
                    title={t("Nenhum agente disponível")}
                    description={t("Ainda não há agente publicado para o seu perfil. Fale com o administrador do Lion.")}
                    action={(
                        <Button variant="secondary" size="sm" onClick={() => void assistants.reload()}>
                            <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                        </Button>
                    )}
                />
            </section>
        );
    }

    const messages = conversation?.messages ?? [];

    return (
        <div className="assistant-chat">
            <AssistantChatSidebar
                agents={available}
                agentsState={assistants}
                selected={selected}
                recentIds={recentIds}
                conversations={conversations.data ?? []}
                conversationsState={conversations}
                activeId={conversation?.id ?? null}
                busy={sending}
                opening={openingId !== null}
                onSelectAgent={chooseAssistant}
                onNew={startConversation}
                onOpen={(id) => void openConversation(id)}
                onRename={(item) => setRenaming({ id: item.id, title: item.title })}
                onRemove={(item) => void removeConversation(item.id, item.title)}
            />

            <section className="mcp-panel assistant-chat__main" aria-labelledby="assistant-chat-title">
                <PanelHeader
                    titleId="assistant-chat-title"
                    title={conversation?.title ?? t("Nova conversa")}
                    description={selected?.name}
                    actions={(
                        <Button
                            variant="secondary"
                            size="sm"
                            aria-expanded={detailsOpen}
                            aria-controls={detailsOpen ? DETAILS_ID : undefined}
                            onClick={() => setDetailsOpen((value) => !value)}
                        >
                            <PanelRight size={16} aria-hidden="true" />{t("Detalhes")}
                        </Button>
                    )}
                />
                <div className={`assistant-chat__body${detailsOpen ? " has-details" : ""}`}>
                {detailsOpen && <AssistantChatDetails id={DETAILS_ID} agent={selected} conversation={conversation} />}
                <div className="assistant-chat__conversation">
                {conversationError && (
                    <FeedbackBanner tone="error" title={t("Conversa não aberta")} message={conversationError} onDismiss={() => setConversationError("")} />
                )}
                {downloadError && (
                    <FeedbackBanner tone="error" title={t("Download não concluído")} message={downloadError} onDismiss={() => setDownloadError("")} />
                )}

                <div className="assistant-chat__messages" aria-live="polite" aria-busy={sending || openingId !== null}>
                    {messages.length === 0 && !pendingQuestion ? (
                        <div className="assistant-chat-welcome">
                            <ProductMark product="lion" size={72} />
                            <h3>{t("Como posso ajudar hoje?")}</h3>
                            <p>{t("Escolha uma sugestão ou escreva sua pergunta.")}</p>
                            <ul className="assistant-starters" aria-label={t("Sugestões")}>
                                {chatSuggestions(selected, newScreens).map((item) => (
                                    <li key={item.title}>
                                        <button type="button" disabled={blocked} onClick={() => fillQuestion(item.text)}>
                                            <SuggestionIcon kind={item.kind} />
                                            <span><strong>{item.title}</strong>{item.hint && <small>{item.hint}</small>}</span>
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        </div>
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
                                        <span className="assistant-message__author">{t("Você")}</span>
                                        <p className="assistant-message__content">{pendingQuestion}</p>
                                    </li>
                                    <li className="assistant-message assistant-message--assistant assistant-message--pending" role="status">
                                        <span className="assistant-message__author">{t("Agente")}</span>
                                        <p className="assistant-message__content">
                                            {selected?.answered_by === "source_code" ? t("A fonte está preparando a resposta…") : t("Buscando nas fontes e escrevendo a resposta…")}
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
                    <FeedbackBanner tone="error" title={t("Decisão não registrada")} message={decisionError} onDismiss={() => setDecisionError("")} />
                )}

                {askError && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Pergunta sem resposta")}
                        message={askError}
                        action={{ label: t("Tentar de novo"), onClick: () => void ask(), busy: sending }}
                        onDismiss={() => setAskError("")}
                    />
                )}

                {newScreens && <PendingAttachments state={attachments} disabled={sending} />}
                <form className="assistant-chat__composer" onSubmit={submit}>
                    <TextAreaField
                        ref={questionRef}
                        id="assistant-chat-question"
                        label={t("Sua pergunta")}
                        labelHidden
                        aria-describedby="assistant-chat-keys"
                        placeholder={pendingAction
                            ? t("Aprove ou negue a ação acima para continuar.")
                            : t("Escreva sua mensagem…")}
                        rows={2}
                        maxLength={QUESTION_LIMIT}
                        value={question}
                        disabled={blocked}
                        onChange={(event) => setQuestion(event.target.value)}
                        onKeyDown={onQuestionKeyDown}
                    />
                    <div className="assistant-chat__composer-bar">
                        {newScreens && (
                            <AttachButton
                                id="assistant-chat-attach"
                                uploading={attachments.uploading}
                                disabled={blocked}
                                onFiles={(files) => void attachments.upload(files)}
                            />
                        )}
                        {tools.length > 0 && (
                            <AgentActionMenu
                                label={t("Ferramentas do agente")}
                                trigger={<><Wrench size={16} aria-hidden="true" />{t("Ferramentas")}<ChevronDown size={15} aria-hidden="true" /></>}
                                disabled={blocked}
                                items={tools.map((item) => ({
                                    label: item.title,
                                    group: item.group,
                                    icon: item.kind === "mcp"
                                        ? <McpServerIcon src={item.icon} size={16} />
                                        : <SuggestionIcon kind={item.kind} />,
                                    onSelect: () => fillQuestion(item.text),
                                }))}
                            />
                        )}
                        <span className="assistant-chat__composer-space" />
                        {newScreens && sending && (
                            <Button variant="danger" size="sm" busy={run.canceling} loadingLabel={t("Cancelando")} onClick={() => void run.cancel()}>
                                <Square size={14} aria-hidden="true" />{t("Cancelar")}
                            </Button>
                        )}
                        <Button
                            type="submit"
                            variant="primary"
                            className="assistant-chat__send"
                            aria-label={t("Enviar")}
                            title={t("Enviar")}
                            busy={sending}
                            loadingLabel={t("Enviando")}
                            disabled={!question.trim() || attachments.uploading || blocked}
                        >
                            <ArrowUp size={19} aria-hidden="true" />
                        </Button>
                    </div>
                </form>
                <p id="assistant-chat-keys" className="assistant-chat__keys">{t("Enter para enviar · Shift + Enter para quebrar linha")}</p>
                </div>
                </div>
            </section>

            {incorporating && (
                <IncorporateDialog
                    attachment={incorporating}
                    onClose={() => setIncorporating(null)}
                    onDone={(baseName) => {
                        setIncorporating(null);
                        notify({ title: t("Anexo guardado"), message: t("Ele entra na base \"{baseName}\" depois de processado.", { baseName }), tone: "success" });
                    }}
                />
            )}

            {renaming && (
                <AssistantFormDialog
                    idPrefix="conversation-rename"
                    eyebrow={t("Conversa")}
                    title={t("Renomear conversa")}
                    description={t("Só você vê suas conversas. O nome novo aparece na lista ao lado.")}
                    icon={<PencilLine size={20} strokeWidth={1.8} />}
                    submitLabel={t("Salvar nome")}
                    errorTitle={t("Nome não salvo")}
                    submitDisabled={!renaming.title.trim()}
                    onSubmit={saveConversationTitle}
                    onClose={() => setRenaming(null)}
                >
                    <TextField
                        id="conversation-rename-title"
                        label={t("Nome da conversa")}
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
