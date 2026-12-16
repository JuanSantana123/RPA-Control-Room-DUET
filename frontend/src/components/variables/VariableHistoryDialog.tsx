// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - HISTÓRICO
// ============================================================
//
// Modal somente leitura com quem criou, mudou ou excluiu a
// variável, e o valor/comentário de antes e de depois. Valor de
// variável escondida aparece como ••••••; revelações também entram.
// ============================================================

import { History, RefreshCw, X } from "lucide-react";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import { variablesApi } from "../../services/variablesApi";
import { getApiErrorMessage } from "../../utils/apiErrors";
import type { GlobalVariable, GlobalVariableAction, GlobalVariableEvent } from "../../types/variables";
import { Button, IconButton } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import FeedbackBanner from "../ui/FeedbackBanner";
import { formatVariableDate } from "./variableFormat";

interface VariableHistoryDialogProps {
    variable: GlobalVariable;
    onClose: () => void;
}

const ID_PREFIX = "variable-history";

const ACTION_LABELS: Record<GlobalVariableAction, string> = {
    created: "Criada",
    updated: "Alterada",
    deleted: "Excluída",
    revealed: "Valor revelado",
};

function ChangeLine({ label, before, after }: { label: string; before: string | null; after: string | null }) {
    if (before === after) return null;
    return (
        <div className="variable-history__change">
            <span className="variable-history__change-label">{label}</span>
            {before !== null && <span className="variable-history__before">{before || "(vazio)"}</span>}
            {before !== null && after !== null && <span aria-hidden="true">→</span>}
            {after !== null && <span className="variable-history__after">{after || "(vazio)"}</span>}
        </div>
    );
}

export default function VariableHistoryDialog({ variable, onClose }: VariableHistoryDialogProps) {
    const [events, setEvents] = useState<GlobalVariableEvent[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [attempt, setAttempt] = useState(0);

    const dialogRef = useDialogFocus<HTMLDivElement>({ open: true, onClose });

    useEffect(() => {
        const controller = new AbortController();
        variablesApi.history(variable.id, controller.signal)
            .then((list) => {
                setEvents(list);
                setError("");
            })
            .catch((err: unknown) => {
                if (controller.signal.aborted) return;
                setError(getApiErrorMessage(err, "Não foi possível carregar o histórico."));
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false);
            });
        return () => controller.abort();
    }, [variable.id, attempt]);

    const retry = () => {
        setLoading(true);
        setAttempt((value) => value + 1);
    };

    return createPortal(
        <div
            className="variable-dialog-overlay ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget) onClose();
            }}
        >
            <div
                ref={dialogRef}
                className="variable-dialog variable-dialog--history ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby={`${ID_PREFIX}-title`}
                aria-describedby={`${ID_PREFIX}-description`}
                tabIndex={-1}
            >
                <header className="variable-dialog__header ui-modal-header">
                    <span className="variable-dialog__icon" aria-hidden="true">
                        <History size={20} strokeWidth={1.8} />
                    </span>
                    <div className="variable-dialog__heading">
                        <h2 id={`${ID_PREFIX}-title`}>Histórico de {variable.name}</h2>
                        <p id={`${ID_PREFIX}-description`}>Quem criou e mudou esta variável, do mais recente ao mais antigo.</p>
                    </div>
                    <IconButton
                        className="variable-dialog__close"
                        label="Fechar histórico"
                        icon={<X size={17} aria-hidden="true" />}
                        onClick={onClose}
                    />
                </header>

                <div className="variable-dialog__body variable-history__body" aria-busy={loading || undefined}>
                    {error ? (
                        <FeedbackBanner
                            tone="error"
                            title="Histórico indisponível"
                            message={error}
                            action={{ label: "Tentar novamente", onClick: retry, busy: loading }}
                        />
                    ) : loading ? (
                        <p className="variable-history__loading" role="status">Carregando histórico...</p>
                    ) : events.length === 0 ? (
                        <EmptyState
                            compact
                            icon={<History />}
                            title="Sem registros"
                            description="Nenhuma mudança foi registrada para esta variável."
                        />
                    ) : (
                        <ol className="variable-history__list">
                            {events.map((event, index) => (
                                <li key={`${event.created_at}-${index}`} className="variable-history__item">
                                    <div className="variable-history__meta">
                                        <strong>{ACTION_LABELS[event.action]}</strong>
                                        <span>{event.username || "Usuário não identificado"}</span>
                                        <time dateTime={event.created_at}>{formatVariableDate(event.created_at)}</time>
                                    </div>
                                    {event.hidden ? (
                                        event.action !== "revealed" && (
                                            <div className="variable-history__change">
                                                <span className="variable-history__change-label">Valor</span>
                                                <span className="variable-history__hidden">•••••• escondido</span>
                                            </div>
                                        )
                                    ) : (
                                        <ChangeLine label="Valor" before={event.old_value} after={event.new_value} />
                                    )}
                                    <ChangeLine label="Comentário" before={event.old_comment} after={event.new_comment} />
                                </li>
                            ))}
                        </ol>
                    )}
                </div>

                <footer className="variable-dialog__actions ui-modal-footer">
                    {!loading && !error && (
                        <Button variant="ghost" onClick={retry}>
                            <RefreshCw size={15} aria-hidden="true" />
                            Atualizar
                        </Button>
                    )}
                    <Button variant="secondary" onClick={onClose}>Fechar</Button>
                </footer>
            </div>
        </div>,
        document.body,
    );
}
