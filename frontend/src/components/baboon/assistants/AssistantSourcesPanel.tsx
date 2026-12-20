// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "FONTES DE CONHECIMENTO"
// ============================================================
//
// AITools:view vê; AITools:create cria e mexe só nas próprias;
// AITools:manage mexe em todas (o servidor manda can_edit em cada
// uma). Uma fonte é o código Python publicado em ZIP (fonte.py). Cada envio vira uma versão nova,
// imutável, com SHA-256.
//
// O modo vem do próprio fonte.py, lido no envio:
// - funções públicas (nome sem "_") viram ferramentas que a IA do
//   Lion escolhe e chama;
// - se existir a função responder, o código escreve a resposta
//   sozinho e a IA do Lion não é usada;
// - baixar é opcional: sem ela, os arquivos não têm download.
//
// - "Configuração" é um JSON livre entregue ao código como
//   contexto["config"] (ex.: a pasta de rede a pesquisar).
// - A credencial vem do Cofre (escopo de automação) e só é lida
//   pelo servidor; esta tela vê apenas o nome.
// - "Testar" roda a função escolhida de verdade e mostra o retorno.
// ============================================================

import { Bot, CircleCheck, FileArchive, FileCode2, FlaskConical, History, KeyRound, Pencil, Plus, RefreshCw, Trash2, Upload, X } from "lucide-react";
import { useCallback, useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    SourceItem,
    SourceSave,
    SourceTestResult,
    SourceVersionItem,
    VaultCredentialOption,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { FilePicker } from "../../ui/FilePicker";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import { AgentActionMenu, AgentCard, AgentCatalogBar, AgentChip, AgentHeaderActions, AgentSummary, type AgentViewMode } from "./agentUi";
import AssistantFormDialog from "./AssistantFormDialog";
import SourceErrorDetails from "./SourceErrorDetails";
import { SOURCE_MODE_LABELS, formatAssistantDate, formatBytes } from "./assistantFormat";
import { intlLocale, t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const MAX_ZIP_BYTES = 20 * 1024 * 1024;

function sourceModeLabel(version: SourceVersionItem | null): string {
    if (!version) return t("Sem versão");
    if (version.mode === "responder") return t("Tipo: {responder} (função responder)", { responder: SOURCE_MODE_LABELS.responder });
    return t("Tipo: {tools} ({tools2})", { tools: SOURCE_MODE_LABELS.tools, tools2: version.tools.map((tool) => tool.name).join(", ") });
}

function SourceMode({ version }: { version: SourceVersionItem }) {
    if (version.mode === "responder") {
        return (
            <div className="assistant-mode">
                <strong>{sourceModeLabel(version)}</strong>
                <p>
                    {t("O fonte.py tem a função responder: ela recebe a pergunta e as últimas mensagens da conversa e devolve a resposta pronta, usando a própria IA. A chave dessa IA fica no Cofre: ligue a credencial em Editar. A IA do Lion e os provedores não são usados, e um agente com esta fonte não pode ter outras fontes.")}
                </p>
                <p>{version.can_download ? t("Arquivos indicados na resposta podem ser baixados (função baixar).") : t("Sem a função baixar: a resposta não oferece download de arquivos.")}</p>
                <FeedbackBanner
                    tone="warning"
                    title={t("Para onde vão os dados")}
                    message={t("O Lion não controla para onde o código envia os dados; isso é responsabilidade da TI que publicou a fonte.")}
                />
            </div>
        );
    }
    return (
        <div className="assistant-mode">
            <strong>{sourceModeLabel(version)}</strong>
            <p>
                {t("A IA do Lion (o provedor do agente) lê a pergunta, escolhe qual destas funções chamar, chama até 5 vezes e escreve a resposta citando os arquivos. Só os trechos que as funções devolvem vão para a IA.")}
            </p>
            <ul className="assistant-tool-list">
                {version.tools.map((tool) => (
                    <li key={tool.name}>
                        <code>{tool.name}</code>
                        <span>{tool.description || t("Sem descrição. A TI pode explicar a função numa docstring.")}</span>
                    </li>
                ))}
            </ul>
            <p>{version.can_download ? t("Arquivos citados podem ser baixados (função baixar).") : t("Sem a função baixar: os arquivos citados não têm download.")}</p>
        </div>
    );
}

function parseConfig(text: string): { value: Record<string, unknown> | null; error: string } {
    if (!text.trim()) return { value: {}, error: "" };
    try {
        const parsed: unknown = JSON.parse(text);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            return { value: null, error: t("Use um objeto JSON, por exemplo {\"pasta\": \"\\\\\\\\servidor\\\\docs\"}.") };
        }
        return { value: parsed as Record<string, unknown>, error: "" };
    } catch {
        return { value: null, error: t("JSON inválido. Confira aspas, vírgulas e chaves.") };
    }
}

function SourceDialog({
    current,
    credentials,
    onSave,
    onClose,
}: {
    current: SourceItem | null;
    credentials: VaultCredentialOption[];
    onSave: (payload: SourceSave) => Promise<void>;
    onClose: () => void;
}) {
    const [name, setName] = useState(current?.name ?? "");
    const [description, setDescription] = useState(current?.description ?? "");
    const [configText, setConfigText] = useState(current ? JSON.stringify(current.config, null, 2) : "{}");
    const [credentialId, setCredentialId] = useState<number | null>(current?.vault_credential_id ?? null);
    // Funções marcadas como "age". Nomes que a versão atual não tem
    // continuam guardados: voltam a valer se a função voltar.
    const [actingTools, setActingTools] = useState<string[]>(current?.acting_tools ?? []);
    const config = parseConfig(configText);
    const tools = current?.current_version?.mode === "tools" ? current.current_version.tools : [];
    const setActs = (toolName: string, acts: boolean) => setActingTools((list) => (
        acts ? [...list.filter((item) => item !== toolName), toolName] : list.filter((item) => item !== toolName)
    ));

    return (
        <AssistantFormDialog
            idPrefix="assistant-source"
            eyebrow={current ? t("Editar fonte") : t("Nova fonte")}
            title={current ? current.name : t("Cadastrar fonte")}
            description={t("Depois de salvar, envie o ZIP com o fonte.py em Nova versão.")}
            submitLabel={current ? t("Salvar fonte") : t("Cadastrar fonte")}
            errorTitle={t("Fonte não salva")}
            submitDisabled={!name.trim() || Boolean(config.error)}
            wide
            onClose={onClose}
            onSubmit={() => onSave({
                name: name.trim(),
                description: description.trim() || null,
                config: config.value ?? {},
                vault_credential_id: credentialId,
                acting_tools: actingTools,
            })}
        >
            <TextField id="assistant-source-name" label={t("Nome")} maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <TextField
                id="assistant-source-description"
                label={t("Descrição")}
                maxLength={500}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
            />
            <TextAreaField
                id="assistant-source-config"
                label={t("Configuração (JSON)")}
                description={t("Entregue ao código como contexto[\"config\"]. Não coloque senhas aqui; use a credencial do Cofre.")}
                rows={5}
                spellCheck={false}
                className="assistant-code-input"
                value={configText}
                error={config.error}
                onChange={(event) => setConfigText(event.target.value)}
            />
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-source-credential">{t("Credencial do Cofre")}</label>
                <PremiumSelect
                    id="assistant-source-credential"
                    aria-label={t("Credencial do Cofre")}
                    value={credentialId === null ? "" : String(credentialId)}
                    onChange={(event) => setCredentialId(event.target.value ? Number(event.target.value) : null)}
                >
                    <option value="">{t("Nenhuma")}</option>
                    {credentials.map((item) => (
                        <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                </PremiumSelect>
                <p className="ui-field__description">
                    {t("Senha ou chave que o código da fonte usa, por exemplo a chave da IA de uma fonte que responde sozinha (campo api_key). Não é a chave do Provedor de IA. Só credenciais de automação; o código recebe em contexto[\"credencial\"].")}
                </p>
            </div>
            {tools.length > 0 && (
                <fieldset className="mcp-role-picker">
                    <legend>{t("O que cada função faz")}</legend>
                    <p className="mcp-role-picker__hint">
                        {t("Lê: só consulta e devolve dados. Age: muda algo em um sistema (envia, apaga, grava). Uma função que age só roda depois de quem conversa clicar em Aprovar, e só em agentes com \"Pode agir\" ligado e provedor com molde de sessão. Marque como age toda função que muda alguma coisa.")}
                    </p>
                    <div className="assistant-tool-acts">
                        {tools.map((tool) => (
                            <Switch
                                key={tool.name}
                                compact
                                label={`${tool.name}: ${actingTools.includes(tool.name) ? t("age") : t("lê")}`}
                                description={tool.description || undefined}
                                checked={actingTools.includes(tool.name)}
                                onChange={(event) => setActs(tool.name, event.target.checked)}
                            />
                        ))}
                    </div>
                </fieldset>
            )}
            {current && tools.length === 0 && (
                <p className="assistant-step__hint">
                    {t("Depois de enviar uma versão com funções, marque aqui quais funções agem (mudam algo em um sistema).")}
                </p>
            )}
        </AssistantFormDialog>
    );
}

function VersionDialog({
    source,
    onPublish,
    onClose,
}: {
    source: SourceItem;
    onPublish: (file: File, notes: string) => Promise<void>;
    onClose: () => void;
}) {
    const [file, setFile] = useState<File | null>(null);
    const [notes, setNotes] = useState("");
    const fileError = !file
        ? ""
        : !file.name.toLowerCase().endsWith(".zip")
            ? t("Envie um arquivo .zip.")
            : file.size > MAX_ZIP_BYTES
                ? t("O ZIP passa de {MAX_ZIP_BYTES}.", { MAX_ZIP_BYTES: formatBytes(MAX_ZIP_BYTES) })
                : "";

    return (
        <AssistantFormDialog
            idPrefix="assistant-version"
            eyebrow={t("Fonte · {name}", { name: source.name })}
            title={t("Publicar nova versão")}
            description={t("O ZIP precisa ter fonte.py na raiz. Funções sem _ no início viram ferramentas da IA do Lion; com a função responder, o código responde sozinho. baixar é opcional. Bibliotecas extras vão num requirements.txt na raiz, cada uma com versão fixa (nome==versão). O código não é executado no envio; só é lido. Quem executa é uma máquina de IA, nunca o Lion.")}
            submitLabel={t("Publicar versão")}
            errorTitle={t("Versão não publicada")}
            submitDisabled={!file || Boolean(fileError)}
            onClose={onClose}
            onSubmit={() => onPublish(file as File, notes)}
        >
            <FilePicker
                label={t("Pacote ZIP")}
                description={t("Até {MAX_ZIP_BYTES}. Bibliotecas extras devem ir dentro do ZIP.", { MAX_ZIP_BYTES: formatBytes(MAX_ZIP_BYTES) })}
                accept=".zip,application/zip"
                file={file}
                onFileChange={setFile}
                buttonLabel={t("Escolher ZIP")}
                emptyLabel={t("Nenhum arquivo escolhido")}
                error={fileError}
            />
            <TextAreaField
                id="assistant-version-notes"
                label={t("Notas da versão")}
                description={t("Opcional. O que mudou.")}
                rows={2}
                maxLength={500}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
            />
        </AssistantFormDialog>
    );
}

function SourceDetail({ source, onPublished }: { source: SourceItem; onPublished: () => void }) {
    const loadVersions = useCallback((signal: AbortSignal) => baboonAssistantsApi.listVersions(source.id, signal), [source.id]);
    const versions = useMcpResource(loadVersions, { enabled: true, errorMessage: t("Não foi possível carregar as versões.") });
    const { notify } = useInteraction();
    const [publishing, setPublishing] = useState(false);
    const [question, setQuestion] = useState("");
    const current = source.current_version;
    const functions = current ? (current.mode === "responder" ? ["responder"] : current.tools.map((tool) => tool.name)) : [];
    const [chosen, setChosen] = useState<string>("");
    const testFunction = functions.includes(chosen) ? chosen : functions[0] ?? null;
    const [testing, setTesting] = useState(false);
    const [testResult, setTestResult] = useState<SourceTestResult | null>(null);
    const [testError, setTestError] = useState("");

    const runTest = async () => {
        if (!question.trim() || testing) return;
        setTesting(true);
        setTestError("");
        setTestResult(null);
        try {
            setTestResult(await baboonAssistantsApi.testSource(source.id, question.trim(), testFunction));
        } catch (err) {
            setTestError(getApiErrorMessage(err, t("Não foi possível testar a fonte.")));
        } finally {
            setTesting(false);
        }
    };

    return (
        <div className="assistant-source-detail">
            {current && (
                <div className="assistant-source-detail__mode">
                    <SourceMode version={current} />
                </div>
            )}
            <div className="assistant-source-detail__block">
                <PanelHeader
                    headingLevel={3}
                    title={t("Versões")}
                    icon={<History size={16} strokeWidth={1.8} />}
                    actions={source.can_edit ? (
                        <Button variant="secondary" size="sm" onClick={() => setPublishing(true)}>
                            <Upload size={15} aria-hidden="true" />{t("Nova versão")}
                        </Button>
                    ) : undefined}
                />
                {versions.error && (
                    <FeedbackBanner
                        tone="error"
                        title={t("Versões desatualizadas")}
                        message={versions.error}
                        action={{ label: t("Tentar de novo"), onClick: versions.reload, busy: versions.loading }}
                    />
                )}
                {!versions.loading && !versions.error && (versions.data ?? []).length === 0 ? (
                    <p className="assistant-chat__hint">{t("Nenhuma versão publicada. Sem versão, a fonte não responde.")}</p>
                ) : (
                    <ol className="assistant-version-list" aria-busy={versions.loading}>
                        {(versions.data ?? []).map((version) => (
                            <li key={version.id}>
                                <strong>{`v${version.version_number}`}</strong>
                                <span>{version.original_filename}</span>
                                <span>{formatBytes(version.size_bytes)}</span>
                                <span>{formatAssistantDate(version.published_at)}</span>
                                <code title="SHA-256">{version.sha256.slice(0, 16)}…</code>
                                <span>{version.mode === "responder" ? t("responde sozinho") : t("funções: {tools}", { tools: version.tools.map((tool) => tool.name).join(", ") })}</span>
                                {version.notes && <p>{version.notes}</p>}
                            </li>
                        ))}
                    </ol>
                )}
            </div>

            {source.can_edit && (
                <div className="assistant-source-detail__block">
                    <PanelHeader
                        headingLevel={3}
                        title={current?.mode === "responder" ? t("Testar resposta") : t("Testar função")}
                        icon={<FlaskConical size={16} strokeWidth={1.8} />}
                    />
                    {functions.length > 1 && (
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor={`assistant-source-test-fn-${source.id}`}>{t("Função")}</label>
                            <PremiumSelect
                                id={`assistant-source-test-fn-${source.id}`}
                                aria-label={t("Função")}
                                value={testFunction ?? ""}
                                onChange={(event) => setChosen(event.target.value)}
                            >
                                {functions.map((name) => <option key={name} value={name}>{name}</option>)}
                            </PremiumSelect>
                        </div>
                    )}
                    <form
                        className="assistant-source-test"
                        onSubmit={(event) => {
                            event.preventDefault();
                            void runTest();
                        }}
                    >
                        <TextField
                            id={`assistant-source-test-${source.id}`}
                            label={current?.mode === "responder" ? t("Pergunta de teste") : t("Texto enviado à função")}
                            maxLength={4000}
                            value={question}
                            onChange={(event) => setQuestion(event.target.value)}
                        />
                        <Button type="submit" variant="secondary" busy={testing} loadingLabel={t("Testando")} disabled={!question.trim() || !current}>
                            {t("Testar")}
                        </Button>
                    </form>
                    {!source.current_version && <p className="assistant-chat__hint">{t("Publique uma versão para testar.")}</p>}
                    {testError && <FeedbackBanner tone="error" title={t("Teste não concluído")} message={testError} onDismiss={() => setTestError("")} />}
                    {testResult && !testResult.ok && (
                        <FeedbackBanner
                            tone="error"
                            title={t("A função {function} falhou", { function: testResult.function ?? "" })}
                            message={serverText(testResult.error) ?? t("Erro na fonte.")}
                            hint={testResult.error_detail ?? undefined}
                        />
                    )}
                    {testResult && testResult.error_step_id !== null && (
                        <SourceErrorDetails key={testResult.error_step_id} stepId={testResult.error_step_id} />
                    )}
                    {testResult?.ok && testResult.text && (
                        <div className="assistant-test-text">
                            <strong>{t("Retorno de {function}", { function: testResult.function ?? t("função") })}</strong>
                            <p>{testResult.text}</p>
                        </div>
                    )}
                    {testResult?.ok && testResult.files.length > 0 && (
                        <p className="assistant-chat__hint">{t("Arquivos indicados: {files}", { files: testResult.files.join(", ") })}</p>
                    )}
                    {testResult?.ok && !testResult.text && (
                        testResult.results.length === 0 ? (
                            <p className="assistant-chat__hint">{t("A função funcionou, mas não devolveu nada para esse texto.")}</p>
                        ) : (
                            <ol className="assistant-test-results">
                                {testResult.results.map((item, index) => (
                                    <li key={`${item.file}-${index}`}>
                                        <strong>{item.file}</strong>
                                        <p>{item.text}</p>
                                    </li>
                                ))}
                            </ol>
                        )
                    )}
                </div>
            )}

            {publishing && (
                <VersionDialog
                    source={source}
                    onClose={() => setPublishing(false)}
                    onPublish={async (file, notes) => {
                        const version = await baboonAssistantsApi.publishVersion(source.id, file, notes);
                        setPublishing(false);
                        await versions.reload();
                        onPublished();
                        notify({ title: t("Versão publicada"), message: `${source.name} v${version.version_number}`, tone: "success" });
                    }}
                />
            )}
        </div>
    );
}

type SourceTab = "all" | "published" | "empty";

export default function AssistantSourcesPanel({ canCreate }: { canCreate: boolean }) {
    const { confirm, notify } = useInteraction();
    const sources = useMcpResource(baboonAssistantsApi.listSources, {
        enabled: true,
        errorMessage: t("Não foi possível carregar as fontes."),
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: canCreate,
        errorMessage: t("Não foi possível carregar as credenciais do Cofre."),
    });
    const [editing, setEditing] = useState<SourceItem | "new" | null>(null);
    const [expanded, setExpanded] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const [tab, setTab] = useState<SourceTab>("all");
    const [view, setView] = useState<AgentViewMode>("grid");
    const [query, setQuery] = useState("");
    const list = sources.data ?? [];
    // As credenciais só servem para cadastrar: quem só vê não pede a lista.
    const reload = async () => { await Promise.all([sources.reload(), canCreate ? credentials.reload() : undefined]); };
    const detailLabel = (item: SourceItem) => (item.can_edit ? t("Versões e teste") : t("Versões"));

    const upsert = (item: SourceItem) => {
        sources.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== item.id);
            return [...others, item].sort((a, b) => a.name.localeCompare(b.name, intlLocale()));
        });
    };

    const remove = async (item: SourceItem) => {
        const accepted = await confirm({
            title: t("Excluir fonte?"),
            description: item.assistant_count > 0
                ? t("A fonte e as versões dela serão apagadas e ela sai de {assistant_count} agente(s). Não há como recuperar.", { assistant_count: item.assistant_count })
                : t("A fonte e as versões dela serão apagadas. Não há como recuperar."),
            detail: item.name,
            confirmLabel: t("Excluir fonte"),
            tone: "danger",
            requireText: { expected: item.name, label: t("Digite o nome da fonte para confirmar") },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteSource(item.id);
            sources.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            if (expanded === item.id) setExpanded(null);
            notify({ title: t("Fonte excluída"), message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível excluir a fonte.")));
        }
    };

    const needle = query.trim().toLocaleLowerCase();
    const counts = {
        all: list.length,
        published: list.filter((item) => item.current_version).length,
        empty: list.filter((item) => !item.current_version).length,
    };
    const visible = list.filter((item) => {
        if (tab === "published" && !item.current_version) return false;
        if (tab === "empty" && item.current_version) return false;
        if (!needle) return true;
        return [item.name, item.description ?? ""].some((value) => value.toLocaleLowerCase().includes(needle));
    });
    const opened = list.find((item) => item.id === expanded) ?? null;

    return (
        <section className="agent-page-section" aria-label={t("Fontes Python")}>
            <AgentHeaderActions>
                <Button
                    variant="ghost"
                    size="sm"
                    busy={sources.loading}
                    loadingLabel={t("Atualizando")}
                    onClick={() => void reload()}
                >
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
                {canCreate && (
                    <Button variant="primary" size="sm" disabled={!credentials.data} onClick={() => setEditing("new")}>
                        <Plus size={15} aria-hidden="true" />{t("Nova fonte")}
                    </Button>
                )}
            </AgentHeaderActions>
            <p className="agent-page-lead">
                {t("ZIP com código Python publicado pela TI. Dois tipos: \"{tools}\" (busca e a IA do Lion responde) ou \"{responder}\" (o código já traz a própria IA).", { tools: SOURCE_MODE_LABELS.tools, responder: SOURCE_MODE_LABELS.responder })}
            </p>
            {(sources.error || credentials.error) && (
                <FeedbackBanner
                    tone="error"
                    title={t("Fontes desatualizadas")}
                    message={sources.error || credentials.error}
                    action={{ label: t("Tentar de novo"), onClick: reload }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title={t("Ação não concluída")} message={actionError} onDismiss={() => setActionError("")} />}

            {list.length > 0 && (
                <AgentSummary
                    label={t("Resumo das fontes Python")}
                    metrics={[
                        { label: counts.all === 1 ? t("Fonte") : t("Fontes"), value: counts.all, icon: <FileCode2 size={22} strokeWidth={1.8} /> },
                        { label: t("Publicadas"), value: counts.published, icon: <CircleCheck size={22} strokeWidth={1.8} /> },
                        { label: t("Usadas por agentes"), value: list.filter((item) => item.assistant_count > 0).length, icon: <Bot size={22} strokeWidth={1.8} /> },
                    ]}
                />
            )}

            {list.length > 0 && (
                <AgentCatalogBar<SourceTab>
                    tabsLabel={t("Filtrar fontes")}
                    tabs={[
                        { id: "all", label: t("Todas"), count: counts.all },
                        { id: "published", label: t("Publicadas"), count: counts.published },
                        { id: "empty", label: t("Sem versão"), count: counts.empty },
                    ]}
                    activeTab={tab}
                    onTabChange={setTab}
                    searchLabel={t("Buscar fonte")}
                    searchPlaceholder={t("Pesquisar fontes...")}
                    query={query}
                    onQueryChange={setQuery}
                    view={view}
                    onViewChange={setView}
                />
            )}

            {!sources.loading && !sources.error && list.length === 0 ? (
                <EmptyState compact icon={<FileArchive size={20} strokeWidth={1.8} />} title={t("Nenhuma fonte")} description={canCreate ? t("Cadastre uma fonte e publique o ZIP com o fonte.py.") : t("Ninguém cadastrou uma fonte ainda.")} />
            ) : !sources.loading && visible.length === 0 ? (
                <EmptyState
                    compact
                    icon={<FileArchive size={20} strokeWidth={1.8} />}
                    title={t("Nenhuma fonte com esses filtros")}
                    description={t("Mude a busca ou a aba para ver mais fontes.")}
                    action={<Button variant="secondary" size="sm" onClick={() => { setTab("all"); setQuery(""); }}>{t("Limpar filtros")}</Button>}
                />
            ) : (
                <ul className={`agent-grid agent-grid--${view}`} aria-busy={sources.loading} aria-label={t("Fontes Python")}>
                    {visible.map((item) => {
                        const open = expanded === item.id;
                        return (
                            <AgentCard
                                key={item.id}
                                className={`assistant-source-row${open ? " is-selected" : ""}`}
                                icon={<FileCode2 size={22} strokeWidth={1.8} />}
                                title={item.name}
                                description={item.description}
                                status={item.current_version
                                    ? { label: t("Versão {version_number}", { version_number: item.current_version.version_number }), tone: "success" }
                                    : { label: t("Sem versão"), tone: "neutral" }}
                                menu={item.can_edit ? (
                                    <AgentActionMenu
                                        label={t("Mais ações de {name}", { name: item.name })}
                                        items={[
                                            { label: t("Excluir"), icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => void remove(item) },
                                        ]}
                                    />
                                ) : undefined}
                                details={(
                                    <div className="agent-entity__chips">
                                        {item.current_version && <AgentChip>{SOURCE_MODE_LABELS[item.current_version.mode]}</AgentChip>}
                                        <AgentChip icon={<KeyRound size={13} aria-hidden="true" />}>{item.vault_credential_name ?? t("Sem credencial")}</AgentChip>
                                        <AgentChip icon={<Bot size={13} aria-hidden="true" />}>
                                            {item.assistant_count === 1 ? t("{n} agente", { n: 1 }) : t("{n} agentes", { n: item.assistant_count })}
                                        </AgentChip>
                                    </div>
                                )}
                                primary={(
                                    <Button
                                        variant={open ? "primary" : "secondary"}
                                        size="sm"
                                        aria-expanded={open}
                                        aria-controls={`assistant-source-detail-${item.id}`}
                                        onClick={() => setExpanded(open ? null : item.id)}
                                    >
                                        <History size={15} aria-hidden="true" />{open ? t("Fechar") : detailLabel(item)}
                                    </Button>
                                )}
                                actions={item.can_edit ? (
                                    <IconButton
                                        size="sm"
                                        label={t("Editar {name}", { name: item.name })}
                                        tooltip={t("Editar")}
                                        disabled={!credentials.data}
                                        icon={<Pencil size={15} aria-hidden="true" />}
                                        onClick={() => setEditing(item)}
                                    />
                                ) : undefined}
                            />
                        );
                    })}
                </ul>
            )}

            {opened && (
                <section
                    id={`assistant-source-detail-${opened.id}`}
                    className="agent-detail-panel assistant-source-row__detail"
                    aria-label={t("{opened} de {name}", { opened: detailLabel(opened), name: opened.name })}
                >
                    <PanelHeader
                        title={`${detailLabel(opened)} · ${opened.name}`}
                        icon={<History size={18} strokeWidth={1.8} />}
                        actions={(
                            <Button variant="ghost" size="sm" onClick={() => setExpanded(null)}>
                                <X size={15} aria-hidden="true" />{t("Fechar")}
                            </Button>
                        )}
                    />
                    {/* key com a versão atual: versão nova limpa o resultado do teste anterior. */}
                    <SourceDetail
                        key={`${opened.id}-${opened.current_version?.id ?? "sem-versao"}`}
                        source={opened}
                        onPublished={() => void sources.reload()}
                    />
                </section>
            )}

            {editing && credentials.data && (
                <SourceDialog
                    current={editing === "new" ? null : editing}
                    credentials={credentials.data}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createSource(payload)
                            : await baboonAssistantsApi.updateSource(editing.id, payload);
                        upsert(saved);
                        setEditing(null);
                        if (editing === "new") setExpanded(saved.id);
                        notify({ title: editing === "new" ? t("Fonte cadastrada") : t("Fonte salva"), message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
