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
//
// A chave vai em cabeçalho. Só com "Permitir chave no endereço"
// ligado (confirmação digitada e auditoria) o molde pode usar
// {chave} depois do "?" em pedido.caminho.
// ============================================================

import { Cloud, PlugZap, Plus, RefreshCw, Server } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    ProviderItem,
    ProviderSave,
    ProviderTemplate,
    ProviderTemplatePreset,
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

const DEFAULT_MODEL = "claude-opus-5-5";
const TEMPLATE_MAX_BYTES = 256 * 1024;
const KEY_IN_URL_CONFIRMATION = "CHAVE NO ENDEREÇO";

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

function ProviderDialog({
    current,
    presets,
    presetsError,
    onSave,
    onClose,
}: {
    current: ProviderItem | null;
    presets: ProviderTemplatePreset[];
    presetsError: string;
    onSave: (payload: ProviderSave) => Promise<void>;
    onClose: () => void;
}) {
    const first = presets[0];
    const [name, setName] = useState(current?.name ?? first?.name.split(" ")[0] ?? "");
    const [model, setModel] = useState(current?.model ?? (first?.id === "claude" ? DEFAULT_MODEL : ""));
    const [baseUrl, setBaseUrl] = useState(current?.base_url ?? first?.base_url ?? "");
    const [templateText, setTemplateText] = useState(formatTemplate(current?.template ?? first?.template));
    const [apiKey, setApiKey] = useState("");
    const [keyInUrl, setKeyInUrl] = useState(Boolean(current?.key_in_url));
    const [keyInUrlConfirmation, setKeyInUrlConfirmation] = useState("");
    const hasKey = Boolean(current?.has_api_key);
    // Já liberada antes: editar não pede de novo.
    const unlocking = keyInUrl && !current?.key_in_url;
    const keyInUrlConfirmed = !unlocking || keyInUrlConfirmation.trim() === KEY_IN_URL_CONFIRMATION;
    const urlError = baseUrl.trim() && !/^https?:\/\/[^\s]+$/i.test(baseUrl.trim())
        ? "Use um endereço que comece com http:// ou https://."
        : "";
    const parsed = parseTemplate(templateText);
    const templateError = parsed.error;
    const incomplete = !name.trim() || !model.trim() || !baseUrl.trim() || Boolean(urlError) || !parsed.template
        || !keyInUrlConfirmed;

    const applyPreset = (preset: ProviderTemplatePreset) => {
        setTemplateText(formatTemplate(preset.template));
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
                api_key: apiKey.trim() || null,
                base_url: baseUrl.trim(),
                template: parsed.template ?? {},
                key_in_url: keyInUrl,
                confirmation: unlocking ? keyInUrlConfirmation.trim() : null,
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
            />
            <TextField
                id="assistant-provider-model"
                label="Modelo"
                description="Nome do modelo no provedor. Ex.: claude-opus-5-5, gpt-5, llama3.1"
                maxLength={80}
                required
                spellCheck={false}
                value={model}
                onChange={(event) => setModel(event.target.value)}
            />
            <TextField
                id="assistant-provider-key"
                label="Chave de API (opcional)"
                description={hasKey
                    ? "Há uma chave salva. Deixe vazio para manter; preencha só para trocar."
                    : "Só se o provedor pedir. Servidores locais costumam não pedir. No molde, ela entra onde estiver escrito {chave}."}
                type="password"
                autoComplete="new-password"
                spellCheck={false}
                maxLength={400}
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
            />
            <div className="ui-field">
                <span className="ui-field__label" id="assistant-provider-presets-label">Molde pronto</span>
                <p className="ui-field__description">
                    Troca o molde abaixo por um ponto de partida. Depois você pode editar qualquer campo.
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
                description="Como montar o pedido (pedido, mensagens, ferramenta) e onde ler a resposta (resposta). Variáveis como {{modelo}} e {{mensagens}} são preenchidas pelo Lion. {chave} vai nos cabeçalhos; depois do ? em pedido.caminho só com a opção abaixo ligada. Valores fixos depois do ? são aceitos, ex.: /chat/completions?api-version=2024-10-21"
                required
                rows={18}
                spellCheck={false}
                autoComplete="off"
                value={templateText}
                error={templateError}
                onChange={(event) => setTemplateText(event.target.value)}
            />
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
    const list = providers.data ?? [];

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
                        <Button variant="primary" size="sm" disabled={presets.loading && !presets.data} onClick={() => setEditing("new")}>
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
                                <p>{`Atualizado em ${formatAssistantDate(item.updated_at)}`}</p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className={`mcp-status mcp-status--${item.has_api_key ? "active" : "off"}`}>
                                    {item.has_api_key ? "Chave salva" : "Sem chave"}
                                </span>
                                {item.key_in_url && (
                                    <span className="mcp-status mcp-status--warning">Chave no endereço</span>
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
                                <Button variant="secondary" size="sm" onClick={() => setEditing(item)}>Editar</Button>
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
