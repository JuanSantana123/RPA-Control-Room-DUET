// ============================================================
// SAVANNAZ BABOON - AGENTES - FERRAMENTAS MCP NO EDITOR
// ============================================================
//
// Um grupo por servidor MCP cadastrado. Marcar ferramentas liga o
// servidor ao agente; desmarcar todas desliga. Ferramenta desligada
// no cadastro do servidor não aparece, a não ser que já esteja
// marcada (aí aparece para desmarcar). Servidor excluído que ainda
// está ligado aparece para desmarcar.
// As dicas vêm do próprio servidor: só informam, quem decide é a
// escolha feita em Servidores MCP.
// ============================================================

import type { McpServerOption, McpToolItem, McpToolLink } from "../../../types/baboonAssistants";
import { CheckList } from "./AssistantFormParts";
import { MCP_POLICY_LABELS, mcpAnnotationHint } from "./mcpFormat";
import { t } from "../../../i18n/index.ts";

function toolNote(tool: McpToolItem | undefined, canAct: boolean): string {
    if (!tool) return t("Não existe mais no servidor: desmarque.");
    if (tool.policy === "off") return t("Desligada em Servidores MCP: não será usada.");
    const parts = [MCP_POLICY_LABELS[tool.policy]];
    if (tool.policy === "act" && !canAct) parts.push(t("só roda com Pode agir ligado"));
    const hint = mcpAnnotationHint(tool.annotations);
    if (hint) parts.push(hint);
    return parts.join(" · ");
}

export default function McpToolPicker({
    servers,
    links,
    canAct,
    onChange,
}: {
    servers: McpServerOption[];
    links: McpToolLink[];
    // Pode agir ligado no editor: ferramenta "Pede aprovação" só roda assim.
    canAct: boolean;
    onChange: (next: McpToolLink[]) => void;
}) {
    const linkOf = new Map(links.map((link) => [link.server_id, link]));
    const known = new Set(servers.map((server) => server.id));
    const missing = links.filter((link) => !known.has(link.server_id));

    const setTools = (serverId: number, tools: string[]) => {
        const others = links.filter((link) => link.server_id !== serverId);
        onChange(tools.length ? [...others, { server_id: serverId, tools }] : others);
    };

    if (servers.length === 0 && missing.length === 0) {
        return (
            <p className="assistant-step__hint">
                {t("Nenhum servidor MCP cadastrado. Quem gerencia cadastra e testa em Servidores MCP.")}
            </p>
        );
    }

    return (
        <div className="mcp-tool-picker">
            {servers.map((server) => {
                const selected = linkOf.get(server.id)?.tools ?? [];
                const byName = new Map(server.tools.map((tool) => [tool.name, tool]));
                const names = [
                    ...server.tools.filter((tool) => tool.policy !== "off" || selected.includes(tool.name)).map((tool) => tool.name),
                    ...selected.filter((name) => !byName.has(name)),
                ];
                const items = names.map((name) => ({ id: name, name: byName.get(name)?.title || name }));
                return (
                    <CheckList<string, { id: string; name: string }>
                        key={server.id}
                        legend={t("Servidor MCP: {name}", { name: server.name })}
                        hint={server.auth_mode === "oauth_user"
                            ? t("Cada pessoa conecta a própria conta em Contas conectadas antes de usar.")
                            : server.description || t("Marque as ferramentas que este agente pode chamar.")}
                        empty={t("Sem ferramentas liberadas. Teste o servidor e escolha as ferramentas em Servidores MCP.")}
                        items={items}
                        selected={selected}
                        onChange={(next) => setTools(server.id, next)}
                        noteFor={(item) => toolNote(byName.get(item.id), canAct)}
                    />
                );
            })}
            {missing.map((link) => (
                <CheckList<string, { id: string; name: string }>
                    key={`missing-${link.server_id}`}
                    legend={t("Servidor MCP nº {server_id} (excluído)", { server_id: link.server_id })}
                    hint={t("Este servidor não existe mais. Desmarque para salvar.")}
                    empty=""
                    items={link.tools.map((name) => ({ id: name, name }))}
                    selected={link.tools}
                    onChange={(next) => setTools(link.server_id, next)}
                />
            ))}
        </div>
    );
}
