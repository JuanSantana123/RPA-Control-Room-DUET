// Painel "Detalhes" de Conversas: só o que o Lion já guarda da conversa.

import { FileText, Wrench } from "lucide-react";

import type { AssistantPublicItem, ConversationDetail } from "../../../types/baboonAssistants";
import { ASSISTANT_RUN_STATUS_LABELS, ASSISTANT_RUN_STEP_KIND_LABELS, formatAssistantDate, formatDuration, runStatusTone } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";

export default function AssistantChatDetails({
    id,
    agent,
    conversation,
}: {
    id: string;
    agent: AssistantPublicItem | null;
    conversation: ConversationDetail | null;
}) {
    const run = conversation?.last_run ?? null;
    const files = [...new Map(
        (conversation?.messages ?? []).flatMap((message) => message.files).map((file) => [file.url || file.name, file]),
    ).values()];

    return (
        <aside id={id} className="assistant-chat-details" aria-label={t("Detalhes da conversa")}>
            <section>
                <h3>{t("Agente")}</h3>
                <p className="assistant-chat-details__name">{agent?.name ?? "—"}</p>
                {agent?.description && <p>{agent.description}</p>}
                <dl>
                    <div><dt>{t("Pasta")}</dt><dd>{agent?.folder_path.length ? agent.folder_path.join(" / ") : t("Sem pasta")}</dd></div>
                    <div><dt>{t("Quem responde")}</dt><dd>{agent?.answered_by === "source_code" ? t("Código da fonte") : t("IA do Lion")}</dd></div>
                </dl>
            </section>
            <section>
                <h3>{t("Última pergunta")}</h3>
                {run ? (
                    <dl>
                        <div><dt>{t("Status")}</dt><dd><span className={`mcp-status mcp-status--${runStatusTone(run.status)}`}>{ASSISTANT_RUN_STATUS_LABELS[run.status]}</span></dd></div>
                        <div><dt>{t("Tempo")}</dt><dd>{formatDuration(run.duration_ms)}</dd></div>
                        <div><dt>{t("Início")}</dt><dd>{formatAssistantDate(run.started_at)}</dd></div>
                    </dl>
                ) : <p>{conversation ? t("O registro desta execução não está mais guardado.") : t("Aparece depois da primeira pergunta.")}</p>}
            </section>
            {run && (
                <section>
                    <h3>{t("Ferramentas usadas")}</h3>
                    {run.tools.length ? (
                        <ul>
                            {run.tools.map((tool) => (
                                <li key={`${tool.kind}:${tool.name ?? ""}`}>
                                    <Wrench size={15} aria-hidden="true" />
                                    <span>{tool.name || ASSISTANT_RUN_STEP_KIND_LABELS[tool.kind]}{tool.name && <small>{ASSISTANT_RUN_STEP_KIND_LABELS[tool.kind]}</small>}</span>
                                </li>
                            ))}
                        </ul>
                    ) : <p>{t("Nenhuma ferramenta nesta resposta.")}</p>}
                </section>
            )}
            {conversation && (
                <section>
                    <h3>{t("Fontes citadas")}</h3>
                    {files.length ? (
                        <ul>
                            {files.map((file) => (
                                <li key={file.url || file.name}><FileText size={15} aria-hidden="true" /><span>{file.name}</span></li>
                            ))}
                        </ul>
                    ) : <p>{t("Nenhum arquivo citado nesta conversa.")}</p>}
                </section>
            )}
        </aside>
    );
}
