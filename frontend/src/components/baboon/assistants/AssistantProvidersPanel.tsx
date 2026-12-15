// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "PROVEDORES DE IA"
// ============================================================
//
// Somente Assistants:manage. Cadastro da IA que escreve as
// respostas no modo ferramentas:
// - Claude (Anthropic, na nuvem, chave obrigatória);
// - Compatível com OpenAI: qualquer servidor que fale o formato
//   /chat/completions com tool calling (Ollama, vLLM, LM Studio,
//   OpenAI...). Endereço obrigatório; chave opcional. O servidor
//   do Lion diz se o endereço sai da rede (runs_in_cloud).
//
// Fontes com a função responder não usam provedor.
//
// A chave é só de escrita: vai criptografada para o servidor e
// nunca volta para a tela; a lista mostra apenas se há chave.
// Deixar o campo vazio ao editar mantém a chave atual.
// ============================================================

import { Cloud, PlugZap, Plus, RefreshCw, Server } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { ProviderItem, ProviderKind, ProviderSave } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatAssistantDate } from "./assistantFormat";

const DEFAULT_MODEL = "claude-opus-5-5";

const KIND_LABELS: Record<ProviderKind, string> = {
    anthropic: "Claude (Anthropic)",
    openai_compatible: "Compatível com OpenAI",
};

function ProviderDialog({
    current,
    onSave,
    onClose,
}: {
    current: ProviderItem | null;
    onSave: (payload: ProviderSave) => Promise<void>;
    onClose: () => void;
}) {
    const [kind, setKind] = useState<ProviderKind>(current?.kind ?? "anthropic");
    const [name, setName] = useState(current?.name ?? "Claude");
    const [model, setModel] = useState(current?.model ?? DEFAULT_MODEL);
    const [baseUrl, setBaseUrl] = useState(current?.base_url ?? "");
    const [apiKey, setApiKey] = useState("");
    const openai = kind === "openai_compatible";
    const hasKey = Boolean(current?.has_api_key) && current?.kind === kind;
    const urlError = openai && baseUrl.trim() && !/^https?:\/\/[^\s]+$/i.test(baseUrl.trim())
        ? "Use um endereço que comece com http:// ou https://."
        : "";
    const incomplete = !name.trim() || (openai && (!model.trim() || !baseUrl.trim())) || Boolean(urlError);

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
                kind,
                model: model.trim() || null,
                api_key: apiKey.trim() || null,
                base_url: openai ? baseUrl.trim() : null,
            })}
        >
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-provider-kind">Tipo</label>
                <PremiumSelect
                    id="assistant-provider-kind"
                    aria-label="Tipo"
                    value={kind}
                    onChange={(event) => {
                        const next = event.target.value as ProviderKind;
                        setKind(next);
                        if (next === "anthropic" && !model.trim()) setModel(DEFAULT_MODEL);
                        if (next === "openai_compatible" && model === DEFAULT_MODEL) setModel("");
                    }}
                >
                    {(Object.keys(KIND_LABELS) as ProviderKind[]).map((value) => (
                        <option key={value} value={value}>{KIND_LABELS[value]}</option>
                    ))}
                </PremiumSelect>
                <p className="ui-field__description">
                    {openai
                        ? "Qualquer servidor no formato da OpenAI com chamada de funções (tool calling): Ollama, vLLM, LM Studio, a própria OpenAI. Pode rodar dentro da empresa."
                        : "Claude, da Anthropic, pela chave de API."}
                </p>
            </div>
            {openai ? (
                <FeedbackBanner
                    tone="info"
                    title="Dentro ou fora da empresa"
                    message="Se o endereço for de um servidor da sua rede, os dados não saem da empresa. Se for da internet, as perguntas e os trechos das fontes são enviados a esse serviço. Depois de salvar, a lista mostra qual é o caso."
                />
            ) : (
                <FeedbackBanner
                    tone="warning"
                    title="Roda na nuvem"
                    message="As perguntas e trechos dos arquivos das fontes são enviados à Anthropic para gerar as respostas."
                />
            )}
            <TextField id="assistant-provider-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            {openai && (
                <TextField
                    id="assistant-provider-url"
                    label="Endereço da API"
                    description="Até o /v1, sem /chat/completions. Ex.: http://servidor-ia:11434/v1"
                    maxLength={300}
                    required
                    spellCheck={false}
                    autoComplete="off"
                    value={baseUrl}
                    error={urlError}
                    onChange={(event) => setBaseUrl(event.target.value)}
                />
            )}
            <TextField
                id="assistant-provider-model"
                label="Modelo"
                description={openai ? "Nome do modelo no servidor. Ex.: llama3.1" : `Vazio usa o padrão: ${DEFAULT_MODEL}.`}
                maxLength={80}
                required={openai}
                spellCheck={false}
                value={model}
                onChange={(event) => setModel(event.target.value)}
            />
            <TextField
                id="assistant-provider-key"
                label={openai ? "Chave de API (opcional)" : "Chave de API"}
                description={hasKey
                    ? "Há uma chave salva. Deixe vazio para manter; preencha só para trocar."
                    : openai
                        ? "Só se o servidor pedir. Servidores locais costumam não pedir."
                        : "Cole a chave criada no Console da Anthropic. Sem chave, o provedor não responde."}
                type="password"
                autoComplete="new-password"
                spellCheck={false}
                maxLength={400}
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
            />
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
                        <Button variant="primary" size="sm" onClick={() => setEditing("new")}>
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
                                <p>{item.base_url ? `${KIND_LABELS[item.kind]} · ${item.base_url}` : KIND_LABELS[item.kind]}</p>
                                <p>{`Atualizado em ${formatAssistantDate(item.updated_at)}`}</p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className={`mcp-status mcp-status--${item.has_api_key ? "active" : item.kind === "anthropic" ? "expired" : "off"}`}>
                                    {item.has_api_key ? "Chave salva" : "Sem chave"}
                                </span>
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
                                    disabled={item.kind === "anthropic" && !item.has_api_key}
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
