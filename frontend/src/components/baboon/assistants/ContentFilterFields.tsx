// ============================================================
// SAVANNAZ BABOON - AGENTES - CAMPOS DO FILTRO DE CONTEÚDO
// ============================================================
//
// Usado em Configurações (padrão da empresa) e na seção Proteções
// do editor do agente (regras próprias, que só somam). O tema só
// existe no agente.
// ============================================================

import { TextAreaField } from "../../ui/TextAreaField";
import { CheckList } from "./AssistantFormParts";
import { FILTER_MASK_OPTIONS, termsError, type ContentFilterDraft } from "./contentFilter";
import { t } from "../../../i18n/index.ts";

export default function ContentFilterFields({
    idPrefix,
    scope,
    draft,
    readOnly,
    onChange,
}: {
    idPrefix: string;
    scope: "company" | "agent";
    draft: ContentFilterDraft;
    readOnly: boolean;
    onChange: (next: ContentFilterDraft) => void;
}) {
    const agent = scope === "agent";
    const blockedError = termsError(draft.blocked);
    const topicError = agent ? termsError(draft.topic) : "";
    return (
        <div className="content-filter-fields">
            <TextAreaField
                id={`${idPrefix}-blocked-terms`}
                label={agent ? t("Termos bloqueados deste agente") : t("Termos bloqueados")}
                description={agent
                    ? t("Um por linha. Somam aos da empresa. A pergunta ou a resposta que citar um deles é recusada.")
                    : t("Um por linha. Vale para todos os agentes. A pergunta ou a resposta que citar um deles é recusada. Compara a palavra inteira, sem diferenciar maiúsculas nem acentos.")}
                rows={5}
                readOnly={readOnly}
                value={draft.blocked}
                error={blockedError}
                onChange={(event) => onChange({ ...draft, blocked: event.target.value })}
            />
            {readOnly ? (
                <p className="assistant-step__hint">
                    {draft.mask.length === 0
                        ? t("Não esconde dados.")
                        : t("Esconde: {FILTER_MASK_OPTIONS}.", { FILTER_MASK_OPTIONS: FILTER_MASK_OPTIONS.filter((option) => draft.mask.includes(option.id)).map((option) => option.name).join(", ") })}
                </p>
            ) : (
                <CheckList
                    legend={agent ? t("Esconder também neste agente") : t("Esconder na pergunta e na resposta")}
                    hint={agent
                        ? t("Soma ao que a empresa já esconde. O dado vira uma marca, como [CPF oculto], antes de ir para a IA e antes de ser gravado.")
                        : t("O dado vira uma marca, como [CPF oculto], antes de ir para a IA e antes de ser gravado.")}
                    empty=""
                    items={FILTER_MASK_OPTIONS}
                    selected={draft.mask}
                    onChange={(next) => onChange({ ...draft, mask: next })}
                />
            )}
            {agent && (
                <TextAreaField
                    id={`${idPrefix}-topic-terms`}
                    label={t("Termos do tema (opcional)")}
                    description={t("Um por linha. Preenchido, a pergunta precisa citar pelo menos um deles; senão, é recusada. Vazio: aceita qualquer tema.")}
                    rows={4}
                    readOnly={readOnly}
                    value={draft.topic}
                    error={topicError}
                    onChange={(event) => onChange({ ...draft, topic: event.target.value })}
                />
            )}
        </div>
    );
}
