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

import { Check, Download, ShieldAlert, X } from "lucide-react";

import type { MessageFile, MessageItem, PendingAction } from "../../../types/baboonAssistants";
import { Button } from "../../ui/Button";
import { formatAssistantDate } from "./assistantFormat";

const SAFE_IMAGE = /^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/;

function safeImages(images: string[] | undefined): string[] {
    return (images ?? []).filter((image) => SAFE_IMAGE.test(image));
}

export function MessageImages({ images, author }: { images: string[] | undefined; author: string }) {
    const shown = safeImages(images);
    if (shown.length === 0) return null;
    return (
        <ul className="assistant-message__images" aria-label="Imagens">
            {shown.map((image, index) => (
                <li key={index}>
                    <img
                        src={image}
                        alt={`Imagem ${index + 1} de ${shown.length} enviada por ${author}`}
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
}: {
    message: MessageItem;
    onDownload?: (file: MessageFile) => void;
    downloading?: number | null;
}) {
    const mine = message.role === "user";
    const author = mine ? "Você" : "Assistente";
    return (
        <li className={`assistant-message assistant-message--${mine ? "user" : "assistant"}`}>
            <span className="assistant-message__author">{author}</span>
            <p className="assistant-message__content">{message.content}</p>
            <MessageImages images={message.images} author={author.toLowerCase()} />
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
                                {onDownload ? (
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
        ? `Função da fonte${action.name ? `: ${action.name}` : ""}`
        : "Ação pedida pelo provedor de IA";
    return (
        <section className="assistant-pending" aria-labelledby="assistant-pending-title" role="group">
            <header className="assistant-pending__header">
                <ShieldAlert size={18} aria-hidden="true" />
                <div>
                    <h3 id="assistant-pending-title">O assistente quer agir</h3>
                    <p>{origin}</p>
                </div>
            </header>
            <p className="assistant-pending__description">{action.description}</p>
            <p className="assistant-pending__expires">
                {`Responda até ${formatAssistantDate(action.expires_at)}. Sem resposta, a ação é negada.`}
            </p>
            {!action.can_approve && (
                <p className="assistant-pending__expires">
                    Este pedido não pode ser aprovado por aqui (por exemplo, um login). Você só pode negar.
                </p>
            )}
            <div className="assistant-pending__actions">
                <Button
                    variant="danger"
                    size="sm"
                    busy={deciding === "deny"}
                    loadingLabel="Negando"
                    disabled={deciding !== null}
                    onClick={() => onDecide(false)}
                >
                    <X size={15} aria-hidden="true" />Negar
                </Button>
                {action.can_approve && (
                    <Button
                        variant="primary"
                        size="sm"
                        busy={deciding === "approve"}
                        loadingLabel="Aprovando"
                        disabled={deciding !== null}
                        onClick={() => onDecide(true)}
                    >
                        <Check size={15} aria-hidden="true" />Aprovar
                    </Button>
                )}
            </div>
        </section>
    );
}
