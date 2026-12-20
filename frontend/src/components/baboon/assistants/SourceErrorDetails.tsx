// ============================================================
// SAVANNAZ BABOON - AGENTES - DETALHES DO ERRO DE UMA FONTE
// ============================================================
//
// Quem gerencia os agentes abre o que o código da Fonte escreveu
// ao falhar. O texto é buscado na máquina só depois do clique, o
// servidor registra quem abriu e não guarda o conteúdo.
//
// O texto vem do código da Fonte: é mostrado sempre como texto.
// ============================================================

import { ChevronDown, ChevronUp } from "lucide-react";
import { useCallback, useId, useState } from "react";

import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { formatAssistantDate } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";

function SourceErrorText({ stepId }: { stepId: number }) {
    const load = useCallback((signal: AbortSignal) => baboonAssistantsApi.getSourceError(stepId, signal), [stepId]);
    const detail = useMcpResource(load, { enabled: true, errorMessage: t("Não foi possível buscar os detalhes na máquina.") });

    if (detail.error) {
        return (
            <FeedbackBanner
                tone="error"
                title={t("Detalhes indisponíveis")}
                message={detail.error}
                action={{ label: t("Tentar de novo"), onClick: detail.reload, busy: detail.loading }}
            />
        );
    }
    if (!detail.data) return <p className="assistant-run-steps__empty" role="status">{t("Buscando na máquina…")}</p>;
    if (detail.data.items.length === 0) {
        return <p className="assistant-run-steps__empty">{t("A máquina não tem mais os detalhes deste erro.")}</p>;
    }
    return (
        <>
            <p className="assistant-run-steps__empty">
                {t("Escrito pelo código da Fonte. Pode conter dados do sistema consultado.")}
            </p>
            {detail.data.items.map((item, index) => (
                <div key={index} className="source-error__item">
                    <span className="source-error__when">
                        {[item.when && formatAssistantDate(item.when), item.operation, item.result].filter(Boolean).join(" · ")}
                    </span>
                    <pre tabIndex={0} aria-label={t("Texto do erro")}>{item.text}</pre>
                </div>
            ))}
        </>
    );
}

export default function SourceErrorDetails({ stepId }: { stepId: number }) {
    const [open, setOpen] = useState(false);
    const contentId = useId();

    return (
        <div className="source-error">
            <Button variant="ghost" size="sm" aria-expanded={open} aria-controls={contentId} onClick={() => setOpen(!open)}>
                {open ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}
                {open ? t("Esconder detalhes do erro") : t("Ver detalhes do erro")}
            </Button>
            <div id={contentId} className="source-error__content" hidden={!open}>
                {open && <SourceErrorText stepId={stepId} />}
            </div>
        </div>
    );
}
