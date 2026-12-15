// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - PÁGINA
// ============================================================
//
// Valores configurados uma vez no Lion e usados por qualquer
// automação. Cada robô recebe, no ambiente do processo, só as
// variáveis que declara em savannaz-variables.json.
//
// - a lista vem de useGlobalVariables (GET /variables);
// - criar, editar e excluir aparecem só com a permissão exata;
// - excluir pede o nome digitado e mostra quem usa a variável.
// ============================================================

import { History, Pencil, Plus, Trash2, Variable } from "lucide-react";
import { useMemo, useState } from "react";

import VariableEditorDialog, { type VariableEditorValues } from "../components/variables/VariableEditorDialog";
import VariableHistoryDialog from "../components/variables/VariableHistoryDialog";
import { formatUsage, formatVariableDate } from "../components/variables/variableFormat";
import AccessModeBadge from "../components/ui/AccessModeBadge";
import { Button, IconButton } from "../components/ui/Button";
import EmptyState from "../components/ui/EmptyState";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import PanelHeader from "../components/ui/PanelHeader";
import SearchField from "../components/ui/SearchField";
import { TableSkeleton } from "../components/ui/Skeletons";
import { useAuth } from "../context/useAuth";
import { useInteraction } from "../context/useInteraction";
import { useGlobalVariables } from "../hooks/variables/useGlobalVariables";
import type { GlobalVariable } from "../types/variables";
import { getApiErrorMessage } from "../utils/apiErrors";

const PAGE_DESCRIPTION = "Valores usados pelas automações. Não guarde senhas aqui — use o Vault.";

type EditorState = { mode: "create" } | { mode: "edit"; variable: GlobalVariable } | null;

export default function Variables() {
    const { can } = useAuth();
    const { confirm, notify } = useInteraction();
    const canCreate = can("Variables:create");
    const canEdit = can("Variables:edit");
    const canDelete = can("Variables:delete");
    const readOnly = !canCreate && !canEdit && !canDelete;

    const { variables, loading, refreshing, loaded, error, reload, create, update, remove } = useGlobalVariables();
    const [search, setSearch] = useState("");
    const [editor, setEditor] = useState<EditorState>(null);
    const [historyOf, setHistoryOf] = useState<GlobalVariable | null>(null);
    const [deletingId, setDeletingId] = useState<number | null>(null);

    const filtered = useMemo(() => {
        const term = search.trim().toLocaleLowerCase("pt-BR");
        if (!term) return variables;
        return variables.filter((variable) => [variable.name, variable.comment]
            .some((text) => text.toLocaleLowerCase("pt-BR").includes(term)));
    }, [search, variables]);

    const saveEditor = async (values: VariableEditorValues) => {
        if (editor?.mode === "edit") {
            await update(editor.variable.id, { value: values.value, comment: values.comment });
            notify({ tone: "success", title: "Variável salva", message: `${editor.variable.name} já vale para as próximas execuções.` });
        } else {
            const created = await create(values);
            notify({ tone: "success", title: "Variável criada", message: `${created.name} está pronta para ser declarada pelos robôs.` });
        }
        setEditor(null);
    };

    const deleteVariable = async (variable: GlobalVariable) => {
        const users = variable.used_by.map(formatUsage);
        const accepted = await confirm({
            title: `Excluir ${variable.name}?`,
            description: users.length > 0
                ? "Os robôs abaixo declaram esta variável. Enquanto ela não existir, as execuções deles vão falhar antes de começar."
                : "Nenhum robô publicado declara esta variável. A exclusão não pode ser desfeita.",
            detail: users.length > 0 ? `Usada por: ${users.join("; ")}` : undefined,
            tone: "danger",
            confirmLabel: "Excluir variável",
            requireText: {
                expected: variable.name,
                label: `Digite ${variable.name} para confirmar`,
                placeholder: variable.name,
            },
        });
        if (!accepted) return;
        setDeletingId(variable.id);
        try {
            await remove(variable);
            notify({ tone: "success", title: "Variável excluída", message: `${variable.name} foi removida.` });
        } catch (err) {
            notify({
                tone: "danger",
                title: "A variável não foi excluída",
                message: getApiErrorMessage(err, "Não foi possível excluir a variável."),
                timeoutMs: null,
            });
        } finally {
            setDeletingId(null);
        }
    };

    const hasSearch = Boolean(search.trim());

    return (
        <div className="variables-page">
            <PageHeader
                eyebrow="Administração"
                title="Variáveis"
                description={PAGE_DESCRIPTION}
                actions={readOnly ? <AccessModeBadge /> : canCreate ? (
                    <Button variant="primary" onClick={() => setEditor({ mode: "create" })}>
                        <Plus size={16} strokeWidth={2} aria-hidden="true" />
                        Nova variável
                    </Button>
                ) : undefined}
            />

            <div className="variables-status" aria-live="polite">
                {error && (
                    <FeedbackBanner
                        tone="error"
                        title={loaded ? "Não foi possível atualizar as variáveis" : "Não foi possível carregar as variáveis"}
                        message={error}
                        hint={loaded ? "A lista abaixo é a última carregada com sucesso." : undefined}
                        action={{ label: "Tentar novamente", onClick: () => void reload(), busy: refreshing }}
                    />
                )}
            </div>

            <section className="variables-panel">
                <PanelHeader
                    icon={<Variable />}
                    title="Variáveis globais"
                    description="Cada robô recebe só as variáveis que declara em savannaz-variables.json."
                    actions={(
                        <span className="variables-panel__count">
                            {hasSearch ? `${filtered.length}/${variables.length}` : variables.length}
                        </span>
                    )}
                />

                {variables.length > 0 && (
                    <div className="variables-toolbar">
                        <SearchField
                            label="Pesquisar variáveis"
                            value={search}
                            placeholder="Pesquisar por nome ou comentário..."
                            onValueChange={setSearch}
                        />
                    </div>
                )}

                {loading && !loaded ? (
                    <TableSkeleton rows={4} columns={5} />
                ) : variables.length === 0 ? (
                    loaded ? (
                        <EmptyState
                            icon={<Variable />}
                            title="Nenhuma variável cadastrada"
                            description="Crie uma variável e declare o nome dela no savannaz-variables.json do robô."
                            action={canCreate ? (
                                <Button size="sm" onClick={() => setEditor({ mode: "create" })}>
                                    <Plus size={15} aria-hidden="true" />
                                    Nova variável
                                </Button>
                            ) : undefined}
                        />
                    ) : null
                ) : filtered.length === 0 ? (
                    <EmptyState
                        icon={<Variable />}
                        title="Nenhuma variável corresponde à pesquisa"
                        description="Tente outro nome ou trecho do comentário."
                        action={<Button size="sm" onClick={() => setSearch("")}>Limpar pesquisa</Button>}
                    />
                ) : (
                    <div className="variables-table-wrapper">
                        <table className="variables-table">
                            <thead>
                                <tr>
                                    <th scope="col">Nome</th>
                                    <th scope="col">Valor</th>
                                    <th scope="col">Comentário</th>
                                    <th scope="col">Usada por</th>
                                    <th scope="col">Alterada</th>
                                    <th scope="col"><span className="sr-only">Ações</span></th>
                                </tr>
                            </thead>
                            <tbody>
                                {filtered.map((variable) => (
                                    <tr key={variable.id}>
                                        <td data-label="Nome">
                                            <code className="variables-table__name">{variable.name}</code>
                                        </td>
                                        <td data-label="Valor">
                                            <code className="variables-table__value" title={variable.value}>
                                                {variable.value || "(vazio)"}
                                            </code>
                                        </td>
                                        <td data-label="Comentário">
                                            {variable.comment
                                                ? <span className="variables-table__comment">{variable.comment}</span>
                                                : <span className="variables-table__muted">Sem comentário</span>}
                                        </td>
                                        <td data-label="Usada por">
                                            {variable.used_by.length > 0 ? (
                                                <ul className="variables-table__usage">
                                                    {variable.used_by.map((usage) => (
                                                        <li key={usage.robot_id}>{formatUsage(usage)}</li>
                                                    ))}
                                                </ul>
                                            ) : <span className="variables-table__muted">Nenhum robô</span>}
                                        </td>
                                        <td data-label="Alterada">
                                            <span className="variables-table__changed">
                                                <time dateTime={variable.updated_at}>{formatVariableDate(variable.updated_at)}</time>
                                                <span>{variable.updated_by_username || variable.created_by_username || "—"}</span>
                                            </span>
                                        </td>
                                        <td className="variables-table__actions">
                                            <IconButton
                                                size="sm"
                                                label={`Ver histórico de ${variable.name}`}
                                                icon={<History size={15} aria-hidden="true" />}
                                                onClick={() => setHistoryOf(variable)}
                                            />
                                            {canEdit && (
                                                <IconButton
                                                    size="sm"
                                                    label={`Editar ${variable.name}`}
                                                    icon={<Pencil size={15} aria-hidden="true" />}
                                                    onClick={() => setEditor({ mode: "edit", variable })}
                                                />
                                            )}
                                            {canDelete && (
                                                <IconButton
                                                    size="sm"
                                                    label={`Excluir ${variable.name}`}
                                                    icon={<Trash2 size={15} aria-hidden="true" />}
                                                    disabled={deletingId === variable.id}
                                                    onClick={() => void deleteVariable(variable)}
                                                />
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            {editor && (
                <VariableEditorDialog
                    variable={editor.mode === "edit" ? editor.variable : undefined}
                    onSubmit={saveEditor}
                    onCancel={() => setEditor(null)}
                />
            )}
            {historyOf && (
                <VariableHistoryDialog variable={historyOf} onClose={() => setHistoryOf(null)} />
            )}
        </div>
    );
}
