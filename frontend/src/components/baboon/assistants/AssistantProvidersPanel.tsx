// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "PROVEDORES DE IA"
// ============================================================
//
// Somente Assistants:manage. Cadastro da IA que escreve as
// respostas no modo ferramentas. Nenhum provedor fica fixo no
// código: cada um tem um molde (JSON) que diz como montar o
// pedido e onde ler a resposta. Claude e OpenAI são moldes
// prontos, editáveis; qualquer outro (DeepSeek, IA local...) é
// só escrever o molde. O servidor valida o molde e diz se o
// endereço sai da rede (runs_in_cloud).
//
// Fontes com a função responder não usam provedor.
//
// A chave é só de escrita: vai criptografada para o servidor e
// nunca volta para a tela; a lista mostra apenas se há chave.
// Deixar o campo vazio ao editar mantém a chave atual. Sem
// chave, os cabeçalhos do molde que usam {chave} não são enviados.
// No lugar de digitar, a chave pode vir de um campo de uma
// credencial do Cofre. Modelo, endereço e molde aceitam
// {{global:NOME}} (Variáveis globais); o servidor troca no uso.
//
// A chave vai em cabeçalho. Só com "Permitir chave no endereço"
// ligado (confirmação digitada e auditoria) o molde pode usar
// {chave} depois do "?" em pedido.caminho.
//
// "Este provedor age": o provedor pode pedir para fazer ações
// (clicar, enviar). Só assistentes com "Pode agir" usam esse
// provedor, e cada ação espera Aprovar ou Negar no chat. Moldes
// com a seção "sessao" conversam por passos e mostram imagens.
// ============================================================

import { Cloud, PlugZap, Plus, RefreshCw, Server } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    GlobalVariableOption,
    ProviderItem,
    ProviderSave,
    ProviderTemplate,
    ProviderTemplatePreset,
    VaultCredentialOption,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import { TextAreaField } from "../../ui/TextAreaField";
import { Switch } from "../../ui/Switch";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatAssistantDate } from "./assistantFormat";
import { ProviderKeyFields, VariableInsert } from "./ProviderFieldSources";
import { initialKeyChoice, keyChoiceIncomplete } from "./providerKeyChoice";

const DEFAULT_MODEL = "claude-opus-5-5";
const TEMPLATE_MAX_BYTES = 256 * 1024;
const KEY_IN_URL_CONFIRMATION = "CHAVE NO ENDEREÇO";
const GLOBAL_VARIABLE = /\{\{\s*global\s*:[^{}]*\}\}/i;

// O endereço com variável é conferido pelo servidor, que sabe o valor.
function addressError(address: string): string {
    const text = address.trim();
    if (!text || GLOBAL_VARIABLE.test(text) || /^https?:\/\/[^\s]+$/i.test(text)) return "";
    return "Use um endereço que comece com http:// ou https://.";
}

// Cursor do campo; sem cursor conhecido, o fim do texto.
function insertAt(text: string, piece: string, start: number | null): string {
    const position = start === null ? text.length : Math.min(start, text.length);
    return text.slice(0, position) + piece + text.slice(position);
}

function formatTemplate(template: ProviderTemplate | undefined): string {
    return template ? JSON.stringify(template, null, 2) : "";
}

function parseTemplate(text: string): { template: ProviderTemplate | null; error: string } {
    if (!text.trim()) return { template: null, error: "" };
    if (new TextEncoder().encode(text).length > TEMPLATE_MAX_BYTES) {
        return { template: null, error: "O molde passa de 256 KB." };
    }
    try {
        const parsed: unknown = JSON.parse(text);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
            return { template: null, error: "O molde precisa ser um objeto JSON: { ... }." };
        }
        return { template: parsed as ProviderTemplate, error: "" };
    } catch {
        return { template: null, error: "O molde não é um JSON válido. Confira vírgulas, aspas e chaves." };
    }
}

// Compara pelo conteúdo, sem depender da ordem das chaves.
function sameJson(a: unknown, b: unknown): boolean {
    if (a === b) return true;
    if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    const keysA = Object.keys(a);
    const keysB = Object.keys(b);
    if (keysA.length !== keysB.length) return false;
    return keysA.every((key) => sameJson((a as Record<string, unknown>)[key], (b as Record<string, unknown>)[key]));
}

function templateOrigin(template: ProviderTemplate | null, presets: ProviderTemplatePreset[]): string {
    if (!template) return "Molde atual: ainda não é um JSON válido.";
    const match = presets.find((preset) => sameJson(preset.template, template));
    return match
        ? `Molde atual: igual ao molde pronto ${match.name}.`
        : "Molde atual: personalizado (diferente dos moldes prontos). É este texto que o Lion usa.";
}

function ProviderDialog({
    current,
    presets,
    presetsError,
    credentials,
    credentialsError,
    variables,
    onSave,
    onClose,
}: {
    current: ProviderItem | null;
    presets: ProviderTemplatePreset[];
    presetsError: string;
    credentials: VaultCredentialOption[] | null;
    credentialsError: string;
    variables: GlobalVariableOption[];
    onSave: (payload: ProviderSave) => Promise<void>;
    onClose: () => void;
}) {
    const first = presets[0];
    const [name, setName] = useState(current?.name ?? first?.name.split(" ")[0] ?? "");
    const [model, setModel] = useState(current?.model ?? (first?.id === "claude" ? DEFAULT_MODEL : ""));
    const [baseUrl, setBaseUrl] = useState(current?.base_url ?? first?.base_url ?? "");
    const [templateText, setTemplateText] = useState(formatTemplate(current?.template ?? first?.template));
    const [keyChoice, setKeyChoice] = useState(() => initialKeyChoice(current));
    const [urlCaret, setUrlCaret] = useState<number | null>(null);
    const [modelCaret, setModelCaret] = useState<number | null>(null);
    const [templateCaret, setTemplateCaret] = useState<number | null>(null);
    const [keyInUrl, setKeyInUrl] = useState(Boolean(current?.key_in_url));
    const [keyInUrlConfirmation, setKeyInUrlConfirmation] = useState("");
    const [acts, setActs] = useState(Boolean(current?.acts));
    // Já liberada antes: editar não pede de novo.
    const unlocking = keyInUrl && !current?.key_in_url;
    const keyInUrlConfirmed = !unlocking || keyInUrlConfirmation.trim() === KEY_IN_URL_CONFIRMATION;
    const urlError = addressError(baseUrl);
    const parsed = parseTemplate(templateText);
    const templateError = parsed.error;
    const incomplete = !name.trim() || !model.trim() || !baseUrl.trim() || Boolean(urlError) || !parsed.template
        || !keyInUrlConfirmed || keyChoiceIncomplete(keyChoice, credentials);

    const applyPreset = (preset: ProviderTemplatePreset) => {
        setTemplateText(formatTemplate(preset.template));
        setTemplateCaret(null);
        const knownUrls = presets.map((entry) => entry.base_url);
        if (!baseUrl.trim() || knownUrls.includes(baseUrl.trim())) setBaseUrl(preset.base_url);
        if (preset.id === "claude" && !model.trim()) setModel(DEFAULT_MODEL);
        if (preset.id !== "claude" && model === DEFAULT_MODEL) setModel("");
    };

    return (
        <AssistantFormDialog
            idPrefix="assistant-provider"
            eyebrow={current ? "Editar provedor" : "Novo provedor"}
            title={current ? current.name : "Cadastrar provedor de IA"}
            description="A chave fica criptografada no Lion e nunca aparece de novo nesta tela."
            submitLabel={current ? "Salvar provedor" : "Cadastrar provedor"}
            errorTitle="Provedor não salvo"
            submitDisabled={incomplete}
            onClose={onClose}
            onSubmit={() => onSave({
                name: name.trim(),
                model: model.trim() || null,
                api_key: keyChoice.source === "typed" ? keyChoice.typed.trim() || null : null,
                key_source: keyChoice.source,
                vault_credential_id: keyChoice.source === "credential" ? keyChoice.credentialId : null,
                vault_field_name: keyChoice.source === "credential" ? keyChoice.fieldName : null,
                base_url: baseUrl.trim(),
                template: parsed.template ?? {},
                key_in_url: keyInUrl,
                confirmation: unlocking ? keyInUrlConfirmation.trim() : null,
                acts,
            })}
        >
            <FeedbackBanner
                tone="info"
                title="Dentro ou fora da empresa"
                message="Se o endereço for de um servidor da sua rede, os dados não saem da empresa. Se for da internet, as perguntas e os trechos das fontes são enviados a esse serviço. Depois de salvar, a lista mostra qual é o caso."
            />
            <TextField id="assistant-provider-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <TextField
                id="assistant-provider-url"
                label="Endereço base"
                description="O começo do endereço da API. O molde diz o caminho depois dele. Ex.: https://api.anthropic.com/v1 ou http://servidor-ia:11434/v1"
                maxLength={300}
                required
                spellCheck={false}
                autoComplete="off"
                value={baseUrl}
                error={urlError}
                onChange={(event) => setBaseUrl(event.target.value)}
                onSelect={(event) => setUrlCaret(event.currentTarget.selectionStart)}
            />
            <VariableInsert
                id="assistant-provider-url-variable"
                fieldLabel="Endereço base"
                variables={variables}
                onInsert={(text) => setBaseUrl((value) => insertAt(value, text, urlCaret))}
            />
            {GLOBAL_VARIABLE.test(baseUrl) && (
                <p className="ui-field__description">
                    Se a variável passar a apontar para outro servidor, o Lion para de enviar até você abrir este
                    provedor e salvar de novo. Assim a chave nunca vai para um servidor que ninguém confirmou.
                </p>
            )}
            <TextField
                id="assistant-provider-model"
                label="Modelo"
                description="Nome do modelo no provedor. Ex.: claude-opus-5-5, gpt-5, llama3.1"
                maxLength={80}
                required
                spellCheck={false}
                value={model}
                onChange={(event) => setModel(event.target.value)}
                onSelect={(event) => setModelCaret(event.currentTarget.selectionStart)}
            />
            <VariableInsert
                id="assistant-provider-model-variable"
                fieldLabel="Modelo"
                variables={variables}
                onInsert={(text) => setModel((value) => insertAt(value, text, modelCaret))}
            />
            <ProviderKeyFields
                current={current}
                choice={keyChoice}
                credentials={credentials}
                credentialsError={credentialsError}
                onChange={setKeyChoice}
            />
            <div className="ui-field">
                <span className="ui-field__label" id="assistant-provider-presets-label">Molde pronto</span>
                <p className="ui-field__description">
                    Troca o molde abaixo por um ponto de partida. Os botões não ficam marcados: o Lion guarda e usa
                    só o texto do molde. Depois você pode editar qualquer campo.
                </p>
                <p className="ui-field__description" role="status" aria-live="polite">
                    {templateOrigin(parsed.template, presets)}
                </p>
                {presetsError ? (
                    <p className="ui-field__description">{presetsError}</p>
                ) : (
                    <div role="group" aria-labelledby="assistant-provider-presets-label" className="assistant-provider-presets">
                        {presets.map((preset) => (
                            <Button key={preset.id} variant="secondary" size="sm" onClick={() => applyPreset(preset)}>
                                {`Usar molde ${preset.name}`}
                            </Button>
                        ))}
                    </div>
                )}
            </div>
            <TextAreaField
                id="assistant-provider-template"
                containerClassName="assistant-provider-template"
                label="Molde (JSON)"
                description="Como montar o pedido (pedido, mensagens, ferramenta) e onde ler a resposta (resposta). Variáveis como {{modelo}} e {{mensagens}} são preenchidas pelo Lion; {{global:NOME}} usa uma Variável global e pode ficar no meio de um texto. {chave} vai nos cabeçalhos; depois do ? em pedido.caminho só com a opção abaixo ligada. Valores fixos depois do ? são aceitos, ex.: /chat/completions?api-version=2024-10-21. Em sessao, os passos são livres: crie quantos quiser, com o nome, o método e o caminho que o provedor pedir, e diga em momentos quais rodam ao abrir, perguntar, ouvir, aprovar, negar e encerrar."
                required
                rows={18}
                spellCheck={false}
                autoComplete="off"
                value={templateText}
                error={templateError}
                onChange={(event) => setTemplateText(event.target.value)}
                onSelect={(event) => setTemplateCaret(event.currentTarget.selectionStart)}
            />
            <VariableInsert
                id="assistant-provider-template-variable"
                fieldLabel="Molde"
                variables={variables}
                disabledReason={templateCaret === null ? "Clique antes no ponto do molde, dentro das aspas, onde a variável deve entrar." : undefined}
                onInsert={(text) => setTemplateText((value) => insertAt(value, text, templateCaret))}
            />
            <Switch
                label="Este provedor age"
                description="Ligue se o provedor pode pedir para fazer ações (clicar, digitar, enviar). Só assistentes com Pode agir ligado usam este provedor, e cada ação espera Aprovar ou Negar de quem conversa."
                checked={acts}
                onChange={(event) => setActs(event.target.checked)}
            />
            {acts && !parsed.template?.sessao && (
                <FeedbackBanner
                    tone="info"
                    title="Molde sem a seção sessao"
                    message="Aprovar e Negar só aparecem com molde de sessão (por exemplo, o molde pronto de agentes). Com este molde, o assistente só responde."
                />
            )}
            <Switch
                label="Permitir chave no endereço"
                description="Só para provedores que não aceitam a chave em cabeçalho. Deixe desligado sempre que possível."
                checked={keyInUrl}
                onChange={(event) => {
                    setKeyInUrl(event.target.checked);
                    setKeyInUrlConfirmation("");
                }}
            />
            {unlocking && (
                <>
                    <FeedbackBanner
                        tone="warning"
                        title="A chave pode ficar gravada em logs e proxies"
                        message="No endereço, a chave pode aparecer em logs de proxies, firewalls e do próprio provedor. O Lion esconde a chave nos logs dele, mas não controla os outros. A liberação fica registrada na auditoria."
                    />
                    <TextField
                        id="assistant-provider-key-in-url-confirmation"
                        label={`Digite ${KEY_IN_URL_CONFIRMATION} para confirmar`}
                        autoComplete="off"
                        spellCheck={false}
                        maxLength={40}
                        required
                        value={keyInUrlConfirmation}
                        onChange={(event) => setKeyInUrlConfirmation(event.target.value)}
                    />
                </>
            )}
        </AssistantFormDialog>
    );
}

export default function AssistantProvidersPanel() {
    const { confirm, notify } = useInteraction();
    const providers = useMcpResource(baboonAssistantsApi.listProviders, {
        enabled: true,
        errorMessage: "Não foi possível carregar os provedores.",
    });
    const [editing, setEditing] = useState<ProviderItem | "new" | null>(null);
    const [testingId, setTestingId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const presets = useMcpResource(baboonAssistantsApi.providerTemplates, {
        enabled: true,
        errorMessage: "Não foi possível carregar os moldes prontos.",
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: true,
        errorMessage: "Não foi possível carregar as credenciais do Cofre.",
    });
    const variables = useMcpResource(baboonAssistantsApi.listGlobalVariables, {
        enabled: true,
        errorMessage: "Não foi possível carregar as variáveis globais.",
    });
    const list = providers.data ?? [];

    // Credencial ou variável criada há pouco precisa aparecer no diálogo.
    const openDialog = (target: ProviderItem | "new") => {
        void credentials.reload();
        void variables.reload();
        setEditing(target);
    };

    const test = async (item: ProviderItem) => {
        setTestingId(item.id);
        setActionError("");
        try {
            const result = await baboonAssistantsApi.testProvider(item.id);
            notify({ title: "Conexão funcionando", message: result.message, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível testar a conexão."));
        } finally {
            setTestingId(null);
        }
    };

    const remove = async (item: ProviderItem) => {
        const accepted = await confirm({
            title: "Excluir provedor?",
            description: "A chave salva será apagada. Assistentes que usam este provedor ficam sem IA e deixam de responder até você escolher outro.",
            detail: item.name,
            confirmLabel: "Excluir provedor",
            tone: "danger",
            requireText: { expected: item.name, label: "Digite o nome do provedor para confirmar" },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteProvider(item.id);
            providers.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            notify({ title: "Provedor excluído", message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir o provedor."));
        }
    };

    return (
        <section className="mcp-panel" aria-labelledby="assistant-providers-title">
            <PanelHeader
                titleId="assistant-providers-title"
                title="Provedores de IA"
                description="A IA do Lion: chama as funções das fontes e escreve a resposta. Fontes do tipo Responde sozinha não usam provedor; a chave delas fica no Cofre."
                icon={<PlugZap size={18} strokeWidth={1.8} />}
                actions={(
                    <>
                        <Button variant="ghost" size="sm" busy={providers.loading} loadingLabel="Atualizando" onClick={() => void providers.reload()}>
                            <RefreshCw size={15} aria-hidden="true" />Atualizar
                        </Button>
                        <Button variant="primary" size="sm" disabled={presets.loading && !presets.data} onClick={() => openDialog("new")}>
                            <Plus size={15} aria-hidden="true" />Novo provedor
                        </Button>
                    </>
                )}
            />
            {providers.error && (
                <FeedbackBanner
                    tone="error"
                    title="Provedores desatualizados"
                    message={providers.error}
                    action={{ label: "Tentar de novo", onClick: providers.reload, busy: providers.loading }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}

            {!providers.loading && !providers.error && list.length === 0 ? (
                <EmptyState compact icon={<PlugZap size={20} strokeWidth={1.8} />} title="Nenhum provedor" description="Cadastre um provedor para poder publicar assistentes." />
            ) : (
                <ul className="mcp-tool-list" aria-busy={providers.loading}>
                    {list.map((item) => (
                        <li key={item.id} className="mcp-tool-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{item.name}</strong>
                                <code>{item.model}</code>
                                {item.base_url && <p>{item.base_url}</p>}
                                {item.vault_field_name && (
                                    <p>{`Chave: credencial ${item.vault_credential_name ?? "excluída"}, campo ${item.vault_field_name}`}</p>
                                )}
                                {item.config_error && <p className="assistant-provider-problem">{item.config_error}</p>}
                                <p>{`Atualizado em ${formatAssistantDate(item.updated_at)}`}</p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className={`mcp-status mcp-status--${item.has_api_key ? "active" : "off"}`}>
                                    {item.vault_field_name ? "Chave do Cofre" : item.has_api_key ? "Chave salva" : "Sem chave"}
                                </span>
                                {item.config_error && (
                                    <span className="mcp-status mcp-status--warning">Precisa de ajuste</span>
                                )}
                                {item.key_in_url && (
                                    <span className="mcp-status mcp-status--warning">Chave no endereço</span>
                                )}
                                {item.acts && (
                                    <span className="mcp-status mcp-status--warning">Age</span>
                                )}
                                {item.runs_in_cloud ? (
                                    <span className="mcp-tool-row__roles"><Cloud size={14} aria-hidden="true" />Roda na nuvem</span>
                                ) : (
                                    <span className="mcp-tool-row__roles"><Server size={14} aria-hidden="true" />Na rede da empresa</span>
                                )}
                            </div>
                            <div className="mcp-tool-row__actions">
                                <Button
                                    variant="secondary"
                                    size="sm"
                                    busy={testingId === item.id}
                                    loadingLabel="Testando"
                                    onClick={() => void test(item)}
                                >
                                    Testar conexão
                                </Button>
                                <Button variant="secondary" size="sm" onClick={() => openDialog(item)}>Editar</Button>
                                <Button variant="danger" size="sm" onClick={() => void remove(item)}>Excluir</Button>
                            </div>
                        </li>
                    ))}
                </ul>
            )}

            {editing && (
                <ProviderDialog
                    current={editing === "new" ? null : editing}
                    presets={presets.data ?? []}
                    presetsError={presets.error}
                    credentials={credentials.data}
                    credentialsError={credentials.error}
                    variables={variables.data ?? []}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createProvider(payload)
                            : await baboonAssistantsApi.updateProvider(editing.id, payload);
                        providers.replace((current) => {
                            const others = (current ?? []).filter((entry) => entry.id !== saved.id);
                            return [...others, saved].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
                        });
                        setEditing(null);
                        notify({ title: editing === "new" ? "Provedor cadastrado" : "Provedor salvo", message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
