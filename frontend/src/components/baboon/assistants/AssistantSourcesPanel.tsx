// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "FONTES DE CONHECIMENTO"
// ============================================================
//
// Somente Assistants:manage. Uma fonte é o código Python que a TI
// publica em ZIP (fonte.py). Cada envio vira uma versão nova,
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

import { Database, FileArchive, FlaskConical, History, Plus, RefreshCw, Upload } from "lucide-react";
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
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { FilePicker } from "../../ui/FilePicker";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { SOURCE_MODE_LABELS, formatAssistantDate, formatBytes } from "./assistantFormat";

const MAX_ZIP_BYTES = 20 * 1024 * 1024;

function sourceModeLabel(version: SourceVersionItem | null): string {
    if (!version) return "Sem versão";
    if (version.mode === "responder") return `Tipo: ${SOURCE_MODE_LABELS.responder} (função responder)`;
    return `Tipo: ${SOURCE_MODE_LABELS.tools} (${version.tools.map((tool) => tool.name).join(", ")})`;
}

function SourceMode({ version }: { version: SourceVersionItem }) {
    if (version.mode === "responder") {
        return (
            <div className="assistant-mode">
                <strong>{sourceModeLabel(version)}</strong>
                <p>
                    O fonte.py tem a função responder: ela recebe a pergunta e as últimas mensagens da conversa e
                    devolve a resposta pronta, usando a própria IA. A chave dessa IA fica no Cofre: ligue a credencial
                    em Editar. A IA do Lion e os provedores não são usados, e um assistente com esta fonte não pode ter
                    outras fontes.
                </p>
                <p>{version.can_download ? "Arquivos indicados na resposta podem ser baixados (função baixar)." : "Sem a função baixar: a resposta não oferece download de arquivos."}</p>
                <FeedbackBanner
                    tone="warning"
                    title="Para onde vão os dados"
                    message="O Lion não controla para onde o código envia os dados; isso é responsabilidade da TI que publicou a fonte."
                />
            </div>
        );
    }
    return (
        <div className="assistant-mode">
            <strong>{sourceModeLabel(version)}</strong>
            <p>
                A IA do Lion (o provedor do assistente) lê a pergunta, escolhe qual destas funções chamar, chama até 5 vezes
                e escreve a resposta citando os arquivos. Só os trechos que as funções devolvem vão para a IA.
            </p>
            <ul className="assistant-tool-list">
                {version.tools.map((tool) => (
                    <li key={tool.name}>
                        <code>{tool.name}</code>
                        <span>{tool.description || "Sem descrição. A TI pode explicar a função numa docstring."}</span>
                    </li>
                ))}
            </ul>
            <p>{version.can_download ? "Arquivos citados podem ser baixados (função baixar)." : "Sem a função baixar: os arquivos citados não têm download."}</p>
        </div>
    );
}

function parseConfig(text: string): { value: Record<string, unknown> | null; error: string } {
    if (!text.trim()) return { value: {}, error: "" };
    try {
        const parsed: unknown = JSON.parse(text);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            return { value: null, error: "Use um objeto JSON, por exemplo {\"pasta\": \"\\\\\\\\servidor\\\\docs\"}." };
        }
        return { value: parsed as Record<string, unknown>, error: "" };
    } catch {
        return { value: null, error: "JSON inválido. Confira aspas, vírgulas e chaves." };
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
            eyebrow={current ? "Editar fonte" : "Nova fonte"}
            title={current ? current.name : "Cadastrar fonte"}
            description="Depois de salvar, envie o ZIP com o fonte.py em Nova versão."
            submitLabel={current ? "Salvar fonte" : "Cadastrar fonte"}
            errorTitle="Fonte não salva"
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
            <TextField id="assistant-source-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <TextField
                id="assistant-source-description"
                label="Descrição"
                maxLength={500}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
            />
            <TextAreaField
                id="assistant-source-config"
                label="Configuração (JSON)"
                description="Entregue ao código como contexto[&quot;config&quot;]. Não coloque senhas aqui; use a credencial do Cofre."
                rows={5}
                spellCheck={false}
                className="assistant-code-input"
                value={configText}
                error={config.error}
                onChange={(event) => setConfigText(event.target.value)}
            />
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-source-credential">Credencial do Cofre</label>
                <PremiumSelect
                    id="assistant-source-credential"
                    aria-label="Credencial do Cofre"
                    value={credentialId === null ? "" : String(credentialId)}
                    onChange={(event) => setCredentialId(event.target.value ? Number(event.target.value) : null)}
                >
                    <option value="">Nenhuma</option>
                    {credentials.map((item) => (
                        <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                </PremiumSelect>
                <p className="ui-field__description">
                    Senha ou chave que o código da fonte usa, por exemplo a chave da IA de uma fonte que responde sozinha
                    (campo api_key). Não é a chave do Provedor de IA. Só credenciais de automação; o código recebe em
                    contexto[&quot;credencial&quot;].
                </p>
            </div>
            {tools.length > 0 && (
                <fieldset className="mcp-role-picker">
                    <legend>O que cada função faz</legend>
                    <p className="mcp-role-picker__hint">
                        Lê: só consulta e devolve dados. Age: muda algo em um sistema (envia, apaga, grava). Uma função
                        que age só roda depois de quem conversa clicar em Aprovar, e só em assistentes com "Pode agir"
                        ligado e provedor com molde de sessão. Marque como age toda função que muda alguma coisa.
                    </p>
                    <div className="assistant-tool-acts">
                        {tools.map((tool) => (
                            <Switch
                                key={tool.name}
                                compact
                                label={`${tool.name}: ${actingTools.includes(tool.name) ? "age" : "lê"}`}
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
                    Depois de enviar uma versão com funções, marque aqui quais funções agem (mudam algo em um sistema).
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
            ? "Envie um arquivo .zip."
            : file.size > MAX_ZIP_BYTES
                ? `O ZIP passa de ${formatBytes(MAX_ZIP_BYTES)}.`
                : "";

    return (
        <AssistantFormDialog
            idPrefix="assistant-version"
            eyebrow={`Fonte · ${source.name}`}
            title="Publicar nova versão"
            description="O ZIP precisa ter fonte.py na raiz. Funções sem _ no início viram ferramentas da IA do Lion; com a função responder, o código responde sozinho. baixar é opcional. Bibliotecas extras vão num requirements.txt na raiz, cada uma com versão fixa (nome==versão). O código não é executado no envio; só é lido. Quem executa é uma máquina de IA, nunca o Lion."
            submitLabel="Publicar versão"
            errorTitle="Versão não publicada"
            submitDisabled={!file || Boolean(fileError)}
            onClose={onClose}
            onSubmit={() => onPublish(file as File, notes)}
        >
            <FilePicker
                label="Pacote ZIP"
                description={`Até ${formatBytes(MAX_ZIP_BYTES)}. Bibliotecas extras devem ir dentro do ZIP.`}
                accept=".zip,application/zip"
                file={file}
                onFileChange={setFile}
                buttonLabel="Escolher ZIP"
                emptyLabel="Nenhum arquivo escolhido"
                error={fileError}
            />
            <TextAreaField
                id="assistant-version-notes"
                label="Notas da versão"
                description="Opcional. O que mudou."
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
    const versions = useMcpResource(loadVersions, { enabled: true, errorMessage: "Não foi possível carregar as versões." });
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
            setTestError(getApiErrorMessage(err, "Não foi possível testar a fonte."));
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
                    title="Versões"
                    icon={<History size={16} strokeWidth={1.8} />}
                    actions={(
                        <Button variant="secondary" size="sm" onClick={() => setPublishing(true)}>
                            <Upload size={15} aria-hidden="true" />Nova versão
                        </Button>
                    )}
                />
                {versions.error && (
                    <FeedbackBanner
                        tone="error"
                        title="Versões desatualizadas"
                        message={versions.error}
                        action={{ label: "Tentar de novo", onClick: versions.reload, busy: versions.loading }}
                    />
                )}
                {!versions.loading && !versions.error && (versions.data ?? []).length === 0 ? (
                    <p className="assistant-chat__hint">Nenhuma versão publicada. Sem versão, a fonte não responde.</p>
                ) : (
                    <ol className="assistant-version-list" aria-busy={versions.loading}>
                        {(versions.data ?? []).map((version) => (
                            <li key={version.id}>
                                <strong>{`v${version.version_number}`}</strong>
                                <span>{version.original_filename}</span>
                                <span>{formatBytes(version.size_bytes)}</span>
                                <span>{formatAssistantDate(version.published_at)}</span>
                                <code title="SHA-256">{version.sha256.slice(0, 16)}…</code>
                                <span>{version.mode === "responder" ? "responde sozinho" : `funções: ${version.tools.map((tool) => tool.name).join(", ")}`}</span>
                                {version.notes && <p>{version.notes}</p>}
                            </li>
                        ))}
                    </ol>
                )}
            </div>

            <div className="assistant-source-detail__block">
                <PanelHeader
                    headingLevel={3}
                    title={current?.mode === "responder" ? "Testar resposta" : "Testar função"}
                    icon={<FlaskConical size={16} strokeWidth={1.8} />}
                />
                {functions.length > 1 && (
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor={`assistant-source-test-fn-${source.id}`}>Função</label>
                        <PremiumSelect
                            id={`assistant-source-test-fn-${source.id}`}
                            aria-label="Função"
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
                        label={current?.mode === "responder" ? "Pergunta de teste" : "Texto enviado à função"}
                        maxLength={4000}
                        value={question}
                        onChange={(event) => setQuestion(event.target.value)}
                    />
                    <Button type="submit" variant="secondary" busy={testing} loadingLabel="Testando" disabled={!question.trim() || !current}>
                        Testar
                    </Button>
                </form>
                {!source.current_version && <p className="assistant-chat__hint">Publique uma versão para testar.</p>}
                {testError && <FeedbackBanner tone="error" title="Teste não concluído" message={testError} onDismiss={() => setTestError("")} />}
                {testResult && !testResult.ok && (
                    <FeedbackBanner
                        tone="error"
                        title={`A função ${testResult.function ?? ""} falhou`}
                        message={testResult.error ?? "Erro na fonte."}
                        hint={testResult.error_detail ?? undefined}
                    />
                )}
                {testResult?.ok && testResult.text && (
                    <div className="assistant-test-text">
                        <strong>{`Retorno de ${testResult.function ?? "função"}`}</strong>
                        <p>{testResult.text}</p>
                    </div>
                )}
                {testResult?.ok && testResult.files.length > 0 && (
                    <p className="assistant-chat__hint">{`Arquivos indicados: ${testResult.files.join(", ")}`}</p>
                )}
                {testResult?.ok && !testResult.text && (
                    testResult.results.length === 0 ? (
                        <p className="assistant-chat__hint">A função funcionou, mas não devolveu nada para esse texto.</p>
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

            {publishing && (
                <VersionDialog
                    source={source}
                    onClose={() => setPublishing(false)}
                    onPublish={async (file, notes) => {
                        const version = await baboonAssistantsApi.publishVersion(source.id, file, notes);
                        setPublishing(false);
                        await versions.reload();
                        onPublished();
                        notify({ title: "Versão publicada", message: `${source.name} v${version.version_number}`, tone: "success" });
                    }}
                />
            )}
        </div>
    );
}

export default function AssistantSourcesPanel() {
    const { confirm, notify } = useInteraction();
    const sources = useMcpResource(baboonAssistantsApi.listSources, {
        enabled: true,
        errorMessage: "Não foi possível carregar as fontes.",
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: true,
        errorMessage: "Não foi possível carregar as credenciais do Cofre.",
    });
    const [editing, setEditing] = useState<SourceItem | "new" | null>(null);
    const [expanded, setExpanded] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const list = sources.data ?? [];

    const upsert = (item: SourceItem) => {
        sources.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== item.id);
            return [...others, item].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
        });
    };

    const remove = async (item: SourceItem) => {
        const accepted = await confirm({
            title: "Excluir fonte?",
            description: item.assistant_count > 0
                ? `A fonte e as versões dela serão apagadas e ela sai de ${item.assistant_count} assistente(s). Não há como recuperar.`
                : "A fonte e as versões dela serão apagadas. Não há como recuperar.",
            detail: item.name,
            confirmLabel: "Excluir fonte",
            tone: "danger",
            requireText: { expected: item.name, label: "Digite o nome da fonte para confirmar" },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteSource(item.id);
            sources.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            if (expanded === item.id) setExpanded(null);
            notify({ title: "Fonte excluída", message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir a fonte."));
        }
    };

    return (
        <section className="mcp-panel" aria-labelledby="assistant-sources-title">
            <PanelHeader
                titleId="assistant-sources-title"
                title="Fontes de conhecimento"
                description={`ZIP com código Python publicado pela TI. Dois tipos: "${SOURCE_MODE_LABELS.tools}" (busca e a IA do Lion responde) ou "${SOURCE_MODE_LABELS.responder}" (o código já traz a própria IA).`}
                icon={<Database size={18} strokeWidth={1.8} />}
                actions={(
                    <>
                        <Button
                            variant="ghost"
                            size="sm"
                            busy={sources.loading}
                            loadingLabel="Atualizando"
                            onClick={() => { void sources.reload(); void credentials.reload(); }}
                        >
                            <RefreshCw size={15} aria-hidden="true" />Atualizar
                        </Button>
                        <Button variant="primary" size="sm" disabled={!credentials.data} onClick={() => setEditing("new")}>
                            <Plus size={15} aria-hidden="true" />Nova fonte
                        </Button>
                    </>
                )}
            />
            {(sources.error || credentials.error) && (
                <FeedbackBanner
                    tone="error"
                    title="Fontes desatualizadas"
                    message={sources.error || credentials.error}
                    action={{ label: "Tentar de novo", onClick: async () => { await Promise.all([sources.reload(), credentials.reload()]); } }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}

            {!sources.loading && !sources.error && list.length === 0 ? (
                <EmptyState compact icon={<FileArchive size={20} strokeWidth={1.8} />} title="Nenhuma fonte" description="Cadastre uma fonte e publique o ZIP com o fonte.py." />
            ) : (
                <ul className="mcp-tool-list" aria-busy={sources.loading}>
                    {list.map((item) => (
                        <li key={item.id} className="mcp-tool-row assistant-source-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{item.name}</strong>
                                {item.description && <p>{item.description}</p>}
                                <p>{`Credencial: ${item.vault_credential_name ?? "nenhuma"} · Usada por ${item.assistant_count} assistente(s)`}</p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className={`mcp-status mcp-status--${item.current_version ? "active" : "off"}`}>
                                    {item.current_version ? `Versão ${item.current_version.version_number}` : "Sem versão"}
                                </span>
                                {item.current_version && (
                                    <span className="mcp-tool-row__roles">
                                        {SOURCE_MODE_LABELS[item.current_version.mode]}
                                    </span>
                                )}
                            </div>
                            <div className="mcp-tool-row__actions">
                                <Button
                                    variant="secondary"
                                    size="sm"
                                    aria-expanded={expanded === item.id}
                                    aria-controls={`assistant-source-detail-${item.id}`}
                                    onClick={() => setExpanded(expanded === item.id ? null : item.id)}
                                >
                                    {expanded === item.id ? "Fechar" : "Versões e teste"}
                                </Button>
                                <Button variant="secondary" size="sm" disabled={!credentials.data} onClick={() => setEditing(item)}>Editar</Button>
                                <Button variant="danger" size="sm" onClick={() => void remove(item)}>Excluir</Button>
                            </div>
                            {expanded === item.id && (
                                <div id={`assistant-source-detail-${item.id}`} className="assistant-source-row__detail">
                                    {/* key com a versão atual: versão nova limpa o resultado do teste anterior. */}
                                    <SourceDetail
                                        key={`${item.id}-${item.current_version?.id ?? "sem-versao"}`}
                                        source={item}
                                        onPublished={() => void sources.reload()}
                                    />
                                </div>
                            )}
                        </li>
                    ))}
                </ul>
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
                        notify({ title: editing === "new" ? "Fonte cadastrada" : "Fonte salva", message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
