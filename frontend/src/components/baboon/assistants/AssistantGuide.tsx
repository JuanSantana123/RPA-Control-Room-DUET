// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - "COMO FUNCIONA"
// ============================================================
//
// Explica as três peças (provedor, fonte, assistente) e onde fica
// cada chave. Texto fixo, sem dados do servidor.
// ============================================================

import { Bot, Database, PlugZap } from "lucide-react";

import { SOURCE_MODE_LABELS } from "./assistantFormat";

export default function AssistantGuide() {
    return (
        <details className="assistant-guide" open>
            <summary>Como funciona: provedor, fonte e assistente</summary>
            <ol className="assistant-guide__steps">
                <li>
                    <PlugZap size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>Provedor de IA</strong>
                        <p>É a IA do Lion, por exemplo o Claude. A chave dela fica na aba Provedores de IA.</p>
                    </div>
                </li>
                <li>
                    <Database size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>Fonte de conhecimento</strong>
                        <p>É o ZIP com o código Python que a TI publica. O Lion descobre o tipo sozinho no envio:</p>
                        <ul>
                            <li>
                                <strong>{SOURCE_MODE_LABELS.tools}:</strong> o código busca nos arquivos e a IA do Lion
                                escreve a resposta. O assistente precisa de um provedor.
                            </li>
                            <li>
                                <strong>{SOURCE_MODE_LABELS.responder}:</strong> o código já traz a própria IA e escreve a
                                resposta. Não usa provedor. A chave que ele usa fica no Cofre, ligada à fonte.
                            </li>
                        </ul>
                    </div>
                </li>
                <li>
                    <Bot size={18} strokeWidth={1.8} aria-hidden="true" />
                    <div>
                        <strong>Assistente</strong>
                        <p>Junta tudo: as fontes que ele consulta, quem escreve a resposta, como responder e quem pode usar.</p>
                    </div>
                </li>
            </ol>
        </details>
    );
}
