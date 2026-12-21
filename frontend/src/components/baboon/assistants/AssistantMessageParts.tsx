// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - PEÇAS DA CONVERSA
// ============================================================
//
// Usadas no chat de quem conversa e no "Testar rascunho".
//
// - Imagens: só data:image png/jpeg/webp em base64. O servidor já
//   filtra; aqui conferimos de novo e nunca carregamos endereço.
// - Ação esperando decisão: mostra o que o assistente quer fazer,
//   até quando vale, e os botões Aprovar e Negar.
// ============================================================

import { BookPlus, Check, Download, ExternalLink, Paperclip, ShieldAlert, X } from "lucide-react";

import type { MessageAttachment, MessageFile, MessageItem, PendingAction } from "../../../types/baboonAssistants";
import { Button, IconButton } from "../../ui/Button";
import { buttonClassName } from "../../ui/buttonClasses";
import { formatAssistantDate } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const SAFE_IMAGE = /^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/;
// Página de site citada: só abre endereço http ou https.
const SAFE_URL = /^https?:\/\//i;

function safeImages(images: string[] | undefined): string[] {
    return (images ?? []).filter((image) => SAFE_IMAGE.test(image));
}

export function MessageImages({ images, author }: { images: string[] | undefined; author: string }) {
    const shown = safeImages(images);
    if (shown.length === 0) return null;
    return (
        <ul className="assistant-message__images" aria-label={t("Imagens")}>
            {shown.map((image, index) => (
                <li key={index}>
                    <img
                        src={image}
                        alt={t("Imagem {index} de {total} enviada por {author}", { index: index + 1, total: shown.length, author })}
                        loading="lazy"
                        decoding="async"
                    />
                </li>
            ))}
        </ul>
    );
}

export function MessageBubble({
    message,
    onDownload,
    downloading = null,
    onDownloadAttachment,
    onIncorporate,
}: {
    message: MessageItem;
    onDownload?: (file: MessageFile) => void;
    downloading?: number | null;
    onDownloadAttachment?: (attachment: MessageAttachment) => void;
    onIncorporate?: (attachment: MessageAttachment) => void;
}) {
    const mine = message.role === "user";
    const author = mine ? t("Você") : t("Agente");
    return (
        <li className={`assistant-message assistant-message--${mine ? "user" : "assistant"}`}>
            <span className="assistant-message__author">{author}</span>
            <p className="assistant-message__content">{message.content}</p>
            <MessageImages images={message.images} author={author.toLowerCase()} />
            {(message.attachments ?? []).length > 0 && (
                <ul className="assistant-message__attachments" aria-label={t("Anexos")}>
                    {message.attachments.map((attachment) => (
                        <li key={attachment.id} className="assistant-attachment">
                            <Paperclip size={14} aria-hidden="true" />
                            <span className="assistant-attachment__name" title={attachment.name}>{attachment.name}</span>
                            {attachment.status === "vencido" && <small>{t("venceu")}</small>}
                            {attachment.status === "sem_texto" && <small>{t("sem texto legível")}</small>}
                            {attachment.status !== "vencido" && onDownloadAttachment && (
                                <IconButton
                                    label={t("Baixar o anexo {name}", { name: attachment.name })}
                                    icon={<Download size={14} aria-hidden="true" />}
                                    size="sm"
                                    onClick={() => onDownloadAttachment(attachment)}
                                />
                            )}
                            {attachment.status !== "vencido" && onIncorporate && (
                                <IconButton
                                    label={t("Guardar o anexo {name} numa base", { name: attachment.name })}
                                    icon={<BookPlus size={14} aria-hidden="true" />}
                                    size="sm"
                                    onClick={() => onIncorporate(attachment)}
                                />
                            )}
                        </li>
                    ))}
                </ul>
            )}
            {message.notices.length > 0 && (
                <ul className="assistant-message__notices" aria-label={t("Avisos")}>
                    {message.notices.map((notice, index) => (
                        <li key={`${message.id}-notice-${index}`}>{serverText(notice)}</li>
                    ))}
                </ul>
            )}
            {message.files.length > 0 && (
                <div className="assistant-message__files">
                    <span>{t("Arquivos citados")}</span>
                    <ul>
                        {message.files.map((file) => (
                            <li key={file.id}>
                                {file.url && SAFE_URL.test(file.url) ? (
                                    <a
                                        className={buttonClassName({ variant: "secondary", size: "sm" })}
                                        href={file.url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        title={file.url}
                                    >
                                        <span className="ui-button__content">
                                            <span className="ui-button__label">
                                                <ExternalLink size={14} aria-hidden="true" />
                                                <span className="assistant-message__file-name">{file.name}</span>
                                                <span className="sr-only"> {t("(abre o site em outra aba)")}</span>
                                            </span>
                                        </span>
                                    </a>
                                ) : onDownload ? (
                                    <Button
                                        variant="secondary"
                                        size="sm"
                                        busy={downloading === file.id}
                                        loadingLabel={t("Baixando")}
                                        onClick={() => onDownload(file)}
                                    >
                                        <Download size={14} aria-hidden="true" />
                                        <span className="assistant-message__file-name" title={file.name}>{file.name}</span>
                                    </Button>
                                ) : (
                                    <span className="assistant-message__file-name" title={file.name}>{file.name}</span>
                                )}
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

export function PendingActionCard({
    action,
    deciding,
    onDecide,
}: {
    action: PendingAction;
    deciding: "approve" | "deny" | null;
    onDecide: (approve: boolean) => void;
}) {
    const origin = action.kind === "source"
        ? (action.name ? t("Função da fonte: {name}", { name: action.name }) : t("Função da fonte"))
        : t("Ação pedida pelo provedor de IA");
    return (
        <section className="assistant-pending" aria-labelledby="assistant-pending-title" role="group">
            <header className="assistant-pending__header">
                <ShieldAlert size={18} aria-hidden="true" />
                <div>
                    <h3 id="assistant-pending-title">{t("O agente quer agir")}</h3>
                    <p>{origin}</p>
                </div>
            </header>
            <p className="assistant-pending__description">{action.description}</p>
            <p className="assistant-pending__expires">
                {t("Responda até {expires_at}. Sem resposta, a ação é negada.", { expires_at: formatAssistantDate(action.expires_at) })}
            </p>
            {!action.can_approve && (
                <p className="assistant-pending__expires">
                    {t("Este pedido não pode ser aprovado por aqui (por exemplo, um login). Você só pode negar.")}
                </p>
            )}
            <div className="assistant-pending__actions">
                <Button
                    variant="danger"
                    size="sm"
                    busy={deciding === "deny"}
                    loadingLabel={t("Negando")}
                    disabled={deciding !== null}
                    onClick={() => onDecide(false)}
                >
                    <X size={15} aria-hidden="true" />{t("Negar")}
                </Button>
                {action.can_approve && (
                    <Button
                        variant="primary"
                        size="sm"
                        busy={deciding === "approve"}
                        loadingLabel={t("Aprovando")}
                        disabled={deciding !== null}
                        onClick={() => onDecide(true)}
                    >
                        <Check size={15} aria-hidden="true" />{t("Aprovar")}
                    </Button>
                )}
            </div>
        </section>
    );
}
