// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - "COMO FUNCIONA"
// ============================================================
//
// Explica as três peças (provedor, fonte, assistente) e onde fica
// cada chave. Texto fixo, sem dados do servidor.
// ============================================================

import { Bot, Database, PlugZap } from "lucide-react";

import { SOURCE_MODE_LABELS } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";

export default function AssistantGuide() {
    return (
        <details className="assistant-guide">
            <summary>{t("Como funciona: provedor, fonte e agente")}</summary>
            <ol className="assistant-guide__steps">
                <li>
                    <PlugZap size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>{t("Provedor de IA")}</strong>
                        <p>{t("É a IA do Lion, por exemplo o Claude. A chave dela fica na página Provedores de IA.")}</p>
                    </div>
                </li>
                <li>
                    <Database size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>{t("Fonte de conhecimento")}</strong>
                        <p>{t("É o ZIP com o código Python que a TI publica. O Lion descobre o tipo sozinho no envio:")}</p>
                        <ul>
                            <li>
                                <strong>{SOURCE_MODE_LABELS.tools}:</strong> {t("o código busca nos arquivos e a IA do Lion escreve a resposta. O agente precisa de um provedor.")}
                            </li>
                            <li>
                                <strong>{SOURCE_MODE_LABELS.responder}:</strong> {t("o código já traz a própria IA e escreve a resposta. Não usa provedor. A chave que ele usa fica no Cofre, ligada à fonte.")}
                            </li>
                        </ul>
                    </div>
                </li>
                <li>
                    <Bot size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>{t("Agente")}</strong>
                        <p>{t("Junta tudo: as fontes que ele consulta, quem escreve a resposta, como responder e quem pode usar.")}</p>
                    </div>
                </li>
            </ol>
        </details>
    );
}
