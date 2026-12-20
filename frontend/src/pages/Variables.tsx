// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - PÁGINA
// ============================================================
//
// Valores configurados uma vez no Lion e usados por qualquer
// automação. Cada robô recebe, no ambiente do processo, só as
// variáveis que lê no código (os.getenv("nome")).
//
// - a lista vem de useGlobalVariables (GET /variables);
// - criar, editar e excluir aparecem só com a permissão exata;
// - excluir pede o nome digitado e mostra quem usa a variável.
// ============================================================

import { Eye, EyeOff, History, Pencil, Plus, Trash2, Variable } from "lucide-react";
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
import { variablesApi } from "../services/variablesApi";
import type { GlobalVariable } from "../types/variables";
import { getApiErrorMessage } from "../utils/apiErrors";
import { t } from "../i18n/index.ts";

type EditorState = { mode: "create" } | { mode: "edit"; variable: GlobalVariable } | null;

export default function Variables() {
    const { can } = useAuth();
    const { confirm, notify } = useInteraction();
    const canCreate = can("Variables:create");
    const canEdit = can("Variables:edit");
    const canDelete = can("Variables:delete");
    const canReveal = can("Variables:reveal");
    const readOnly = !canCreate && !canEdit && !canDelete;

    const { variables, loading, refreshing, loaded, error, reload, create, update, remove } = useGlobalVariables();
    const [search, setSearch] = useState("");
    const [editor, setEditor] = useState<EditorState>(null);
    const [historyOf, setHistoryOf] = useState<GlobalVariable | null>(null);
    const [deletingId, setDeletingId] = useState<number | null>(null);
    // Valores revelados ficam só aqui, fora dos dados atualizados pelo polling.
    const [revealed, setRevealed] = useState<Record<number, string>>({});
    const [revealingId, setRevealingId] = useState<number | null>(null);

    const forget = (id: number) => setRevealed((current) => {
        if (!(id in current)) return current;
        const next = { ...current };
        delete next[id];
        return next;
    });

    const toggleReveal = async (variable: GlobalVariable) => {
        if (variable.id in revealed) {
            forget(variable.id);
            return;
        }
        setRevealingId(variable.id);
        try {
            const value = await variablesApi.reveal(variable.id);
            setRevealed((current) => ({ ...current, [variable.id]: value }));
        } catch (err) {
            notify({
                tone: "danger",
                title: t("O valor não foi revelado"),
                message: getApiErrorMessage(err, t("Não foi possível revelar o valor.")),
                timeoutMs: null,
            });
        } finally {
            setRevealingId(null);
        }
    };

    const filtered = useMemo(() => {
        const term = search.trim().toLocaleLowerCase("pt-BR");
        if (!term) return variables;
        return variables.filter((variable) => [variable.name, variable.comment]
            .some((text) => text.toLocaleLowerCase("pt-BR").includes(term)));
    }, [search, variables]);

    const saveEditor = async (values: VariableEditorValues) => {
        if (editor?.mode === "edit") {
            await update(editor.variable.id, {
                comment: values.comment,
                hidden: values.hidden,
                ...(values.value === undefined ? {} : { value: values.value }),
            });
            forget(editor.variable.id);
            notify({ tone: "success", title: t("Variável salva"), message: t("{name} já vale para as próximas execuções.", { name: editor.variable.name }) });
        } else {
            const created = await create({
                name: values.name,
                value: values.value ?? "",
                comment: values.comment,
                hidden: values.hidden,
            });
            notify({ tone: "success", title: t("Variável criada"), message: t("{name} está pronta para ser lida pelos robôs.", { name: created.name }) });
        }
        setEditor(null);
    };

    const deleteVariable = async (variable: GlobalVariable) => {
        const users = variable.used_by.map(formatUsage);
        const accepted = await confirm({
            title: t("Excluir {name}?", { name: variable.name }),
            description: users.length > 0
                ? t("Os robôs abaixo leem esta variável. Enquanto ela não existir, as execuções deles vão falhar antes de começar.")
                : t("Nenhum robô publicado lê esta variável. A exclusão não pode ser desfeita."),
            detail: users.length > 0 ? t("Usada por: {users}", { users: users.join("; ") }) : undefined,
            tone: "danger",
            confirmLabel: t("Excluir variável"),
            requireText: {
                expected: variable.name,
                label: t("Digite {name} para confirmar", { name: variable.name }),
                placeholder: variable.name,
            },
        });
        if (!accepted) return;
        setDeletingId(variable.id);
        try {
            await remove(variable);
            forget(variable.id);
            notify({ tone: "success", title: t("Variável excluída"), message: t("{name} foi removida.", { name: variable.name }) });
        } catch (err) {
            notify({
                tone: "danger",
                title: t("A variável não foi excluída"),
                message: getApiErrorMessage(err, t("Não foi possível excluir a variável.")),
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
                eyebrow={t("Administração")}
                title={t("Variáveis")}
                description={t("Valores usados pelas automações. Não guarde senhas aqui — use o Vault.")}
                actions={readOnly ? <AccessModeBadge /> : canCreate ? (
                    <Button variant="primary" onClick={() => setEditor({ mode: "create" })}>
                        <Plus size={16} strokeWidth={2} aria-hidden="true" />
                        {t("Nova variável")}
                    </Button>
                ) : undefined}
            />

            <div className="variables-status" aria-live="polite">
                {error && (
                    <FeedbackBanner
                        tone="error"
                        title={loaded ? t("Não foi possível atualizar as variáveis") : t("Não foi possível carregar as variáveis")}
                        message={error}
                        hint={loaded ? t("A lista abaixo é a última carregada com sucesso.") : undefined}
                        action={{ label: t("Tentar novamente"), onClick: () => void reload(), busy: refreshing }}
                    />
                )}
            </div>

            <section className="variables-panel">
                <PanelHeader
                    icon={<Variable />}
                    title={t("Variáveis globais")}
                    description={t("Cada robô recebe só as variáveis que lê no código, como os.getenv(\"nome\").")}
                    actions={(
                        <span className="variables-panel__count">
                            {hasSearch ? `${filtered.length}/${variables.length}` : variables.length}
                        </span>
                    )}
                />

                {variables.length > 0 && (
                    <div className="variables-toolbar">
                        <SearchField
                            label={t("Pesquisar variáveis")}
                            value={search}
                            placeholder={t("Pesquisar por nome ou comentário...")}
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
                            title={t("Nenhuma variável cadastrada")}
                            description={t("Crie uma variável e leia no robô com os.getenv(\"nome\").")}
                            action={canCreate ? (
                                <Button size="sm" onClick={() => setEditor({ mode: "create" })}>
                                    <Plus size={15} aria-hidden="true" />
                                    {t("Nova variável")}
                                </Button>
                            ) : undefined}
                        />
                    ) : null
                ) : filtered.length === 0 ? (
                    <EmptyState
                        icon={<Variable />}
                        title={t("Nenhuma variável corresponde à pesquisa")}
                        description={t("Tente outro nome ou trecho do comentário.")}
                        action={<Button size="sm" onClick={() => setSearch("")}>{t("Limpar pesquisa")}</Button>}
                    />
                ) : (
                    <div className="variables-table-wrapper">
                        <table className="variables-table">
                            <thead>
                                <tr>
                                    <th scope="col">{t("Nome")}</th>
                                    <th scope="col">{t("Valor")}</th>
                                    <th scope="col">{t("Comentário")}</th>
                                    <th scope="col">{t("Usada por")}</th>
                                    <th scope="col">{t("Alterada")}</th>
                                    <th scope="col"><span className="sr-only">{t("Ações")}</span></th>
                                </tr>
                            </thead>
                            <tbody>
                                {filtered.map((variable) => (
                                    <tr key={variable.id}>
                                        <td data-label={t("Nome")}>
                                            <code className="variables-table__name">{variable.name}</code>
                                        </td>
                                        <td data-label={t("Valor")}>
                                            {variable.hidden ? (
                                                <span className="variables-table__hidden">
                                                    {variable.id in revealed ? (
                                                        <code className="variables-table__value" title={revealed[variable.id]}>
                                                            {revealed[variable.id] || "(vazio)"}
                                                        </code>
                                                    ) : (
                                                        <code className="variables-table__value" aria-label={t("Valor escondido")}>
                                                            ••••••
                                                        </code>
                                                    )}
                                                    {canReveal && (
                                                        <IconButton
                                                            size="sm"
                                                            label={variable.id in revealed
                                                                ? t("Esconder valor de {name}", { name: variable.name })
                                                                : t("Revelar valor de {name}", { name: variable.name })}
                                                            icon={variable.id in revealed
                                                                ? <EyeOff size={15} aria-hidden="true" />
                                                                : <Eye size={15} aria-hidden="true" />}
                                                            aria-pressed={variable.id in revealed}
                                                            disabled={revealingId === variable.id}
                                                            onClick={() => void toggleReveal(variable)}
                                                        />
                                                    )}
                                                </span>
                                            ) : (
                                                <code className="variables-table__value" title={variable.value ?? ""}>
                                                    {variable.value || "(vazio)"}
                                                </code>
                                            )}
                                        </td>
                                        <td data-label={t("Comentário")}>
                                            {variable.comment
                                                ? <span className="variables-table__comment">{variable.comment}</span>
                                                : <span className="variables-table__muted">{t("Sem comentário")}</span>}
                                        </td>
                                        <td data-label={t("Usada por")}>
                                            {variable.used_by.length > 0 ? (
                                                <ul className="variables-table__usage">
                                                    {variable.used_by.map((usage) => (
                                                        <li key={usage.robot_id}>{formatUsage(usage)}</li>
                                                    ))}
                                                </ul>
                                            ) : <span className="variables-table__muted">{t("Nenhum robô")}</span>}
                                        </td>
                                        <td data-label={t("Alterada")}>
                                            <span className="variables-table__changed">
                                                <time dateTime={variable.updated_at}>{formatVariableDate(variable.updated_at)}</time>
                                                <span>{variable.updated_by_username || variable.created_by_username || "—"}</span>
                                            </span>
                                        </td>
                                        <td className="variables-table__actions">
                                            <IconButton
                                                size="sm"
                                                label={t("Ver histórico de {name}", { name: variable.name })}
                                                icon={<History size={15} aria-hidden="true" />}
                                                onClick={() => setHistoryOf(variable)}
                                            />
                                            {canEdit && (
                                                <IconButton
                                                    size="sm"
                                                    label={t("Editar {name}", { name: variable.name })}
                                                    icon={<Pencil size={15} aria-hidden="true" />}
                                                    onClick={() => setEditor({ mode: "edit", variable })}
                                                />
                                            )}
                                            {canDelete && (
                                                <IconButton
                                                    size="sm"
                                                    label={t("Excluir {name}", { name: variable.name })}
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
                    canReveal={canReveal}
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
