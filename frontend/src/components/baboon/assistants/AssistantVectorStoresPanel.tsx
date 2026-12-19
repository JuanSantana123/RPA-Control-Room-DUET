// ============================================================
// SAVANNAZ BABOON - AGENTES - ABA "BANCOS DE VETORES"
// ============================================================
//
// AIConnections:view vê; AIConnections:manage cria, testa, edita
// e exclui. Onde as bases de conhecimento guardam
// os vetores da busca por significado. Podem existir vários bancos
// ao mesmo tempo; cada base escolhe o seu na tela da base.
//
// - Banco do Lion: o pgvector do próprio servidor (banco separado
//   do banco do Control Room). Sempre existe; só o nome muda.
// - PostgreSQL: outro servidor com a extensão vector. O endereço
//   vai sem senha; a senha é digitada ou vem do Cofre.
// - HTTP: qualquer serviço de vetores (Qdrant, Pinecone, Weaviate,
//   Milvus, Chroma...) descrito por um molde JSON editável. Nada
//   fica fixo no código. Quem chama pode ser o Lion ou as máquinas
//   de IA (quando só elas alcançam o serviço).
//
// A senha ou chave é só de escrita, como nos provedores. Excluir
// só vale para banco sem bases; o do Lion não é excluído.
// ============================================================

import { BookOpen, Database, Globe, KeyRound, Layers, Pencil, Plug, Plus, RefreshCw, Server, Trash2 } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    VaultCredentialOption,
    VectorStoreCallVia,
    VectorStoreItem,
    VectorStoreKind,
    VectorStoreSave,
    VectorStoreTemplatePreset,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button, IconButton } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import AssistantFormDialog from "./AssistantFormDialog";
import { AgentActionMenu, AgentCard, AgentCatalogBar, AgentChip, AgentHeaderActions } from "./agentUi";
import { ProviderKeyFields } from "./ProviderFieldSources";
import { initialKeyChoice, keyChoiceIncomplete } from "./providerKeyChoice";
import { formatTemplate, KEY_IN_URL_CONFIRMATION, parseTemplate, type TemplateObject } from "./templateJson";

const KIND_LABELS: Record<VectorStoreKind, string> = {
    lion: "Banco do Lion (pgvector)",
    postgres: "PostgreSQL (pgvector)",
    http: "Serviço HTTP",
};

const CALL_VIA_LABELS: Record<VectorStoreCallVia, string> = {
    lion: "O Lion chama",
    maquinas_ia: "As máquinas de IA chamam",
};

const POSTGRES_PLACEHOLDER = "postgresql://usuario@servidor:5432/banco";

// Ponto de partida genérico: troque caminhos e campos conforme a
// documentação do serviço. {chave} é a chave; {{...}} são os dados
// que o Lion preenche em cada operação.
const HTTP_SKELETON: TemplateObject = {
    cabecalhos: { Authorization: "Bearer {chave}" },
    operacoes: {
        testar: { metodo: "GET", caminho: "/saude" },
        gravar: {
            metodo: "POST",
            caminho: "/colecoes/{{colecao}}/pontos",
            corpo: { pontos: "{{pontos}}" },
            ponto: { id: "{{id}}", vetor: "{{vetor}}", documento_id: "{{documento_id}}" },
            lote_maximo: 100,
        },
        buscar: {
            metodo: "POST",
            caminho: "/colecoes/{{colecao}}/buscar",
            corpo: { vetor: "{{vetor}}", limite: "{{limite}}" },
            resultado: { lista: "resultados", id: "id" },
        },
        apagar_documento: {
            metodo: "POST",
            caminho: "/colecoes/{{colecao}}/apagar",
            corpo: { documento_id: "{{documento_id}}" },
        },
    },
};

const TEMPLATE_HELP = "Obrigatórias em operacoes: testar, gravar (com ponto e lote_maximo), buscar (com resultado.lista e resultado.id) "
    + "e apagar_documento. Opcionais: criar_colecao e apagar_colecao. Marcadores: {{colecao}}, {{pontos}}, {{id}}, {{vetor}}, "
    + "{{documento_id}}, {{limite}} e {chave}.";

function postgresAddressError(address: string): string {
    const text = address.trim();
    if (!text) return "";
    if (!/^postgres(ql)?:\/\/[^\s]+$/i.test(text)) return `Use um endereço como ${POSTGRES_PLACEHOLDER}.`;
    if (/^postgres(ql)?:\/\/[^/@]*:[^/@]*@/i.test(text)) return "Tire a senha do endereço e informe no campo Senha.";
    return "";
}

function httpAddressError(address: string): string {
    const text = address.trim();
    if (!text || /^https?:\/\/[^\s]+$/i.test(text)) return "";
    return "Use um endereço que comece com http:// ou https://.";
}

function keyLabel(item: VectorStoreItem): string {
    const secret = item.kind === "postgres" ? "Senha" : "Chave";
    if (item.vault_field_name) return `${secret}: credencial ${item.vault_credential_name ?? "excluída"}, campo ${item.vault_field_name}`;
    return item.has_api_key ? `${secret} salva` : `Sem ${secret.toLocaleLowerCase("pt-BR")}`;
}

function VectorStoreDialog({
    current,
    presets,
    presetsError,
    credentials,
    credentialsError,
    onSave,
    onClose,
}: {
    current: VectorStoreItem | null;
    presets: VectorStoreTemplatePreset[];
    presetsError: string;
    credentials: VaultCredentialOption[] | null;
    credentialsError: string;
    onSave: (payload: VectorStoreSave) => Promise<void>;
    onClose: () => void;
}) {
    const lion = current?.kind === "lion";
    const [name, setName] = useState(current?.name ?? "");
    const [kind, setKind] = useState<"postgres" | "http">(current?.kind === "http" ? "http" : "postgres");
    const [baseUrl, setBaseUrl] = useState(current?.base_url ?? "");
    const [templateText, setTemplateText] = useState(
        formatTemplate(current?.kind === "http" ? current.template : HTTP_SKELETON),
    );
    const [keyChoice, setKeyChoice] = useState(() => initialKeyChoice(current));
    const [callVia, setCallVia] = useState<VectorStoreCallVia>(current?.call_via ?? "lion");
    const [keyInUrl, setKeyInUrl] = useState(Boolean(current?.key_in_url));
    const [keyInUrlConfirmation, setKeyInUrlConfirmation] = useState("");

    const http = kind === "http";
    // A chave salva é de outro tipo: trocar o tipo pede a nova.
    const keyOwner = current && current.kind === kind ? current : null;
    const unlocking = http && keyInUrl && !(current?.kind === "http" && current.key_in_url);
    const keyInUrlConfirmed = !unlocking || keyInUrlConfirmation.trim() === KEY_IN_URL_CONFIRMATION;
    const urlError = http ? httpAddressError(baseUrl) : postgresAddressError(baseUrl);
    const parsed = parseTemplate(templateText);
    const incomplete = lion
        ? !name.trim()
        : !name.trim() || !baseUrl.trim() || Boolean(urlError)
            || (http && (!parsed.template || !keyInUrlConfirmed))
            || keyChoiceIncomplete(keyChoice, credentials);

    const changeKind = (next: "postgres" | "http") => {
        if (next === kind) return;
        setKind(next);
        setBaseUrl(current && current.kind === next ? current.base_url ?? "" : "");
        setKeyChoice(initialKeyChoice(current && current.kind === next ? current : null));
        setKeyInUrl(false);
        setKeyInUrlConfirmation("");
    };

    const applyPreset = (preset: VectorStoreTemplatePreset) => {
        setTemplateText(formatTemplate(preset.template));
        const known = presets.map((entry) => entry.base_url);
        if (!baseUrl.trim() || known.includes(baseUrl.trim())) setBaseUrl(preset.base_url);
    };

    const payload = (): VectorStoreSave => {
        if (lion) return { name: name.trim() };
        const key = {
            api_key: keyChoice.source === "typed" ? keyChoice.typed.trim() || null : null,
            key_source: keyChoice.source,
            vault_credential_id: keyChoice.source === "credential" ? keyChoice.credentialId : null,
            vault_field_name: keyChoice.source === "credential" ? keyChoice.fieldName : null,
        };
        if (!http) return { name: name.trim(), kind, base_url: baseUrl.trim(), key_in_url: false, ...key };
        return {
            name: name.trim(),
            kind,
            base_url: baseUrl.trim(),
            template: parsed.template ?? {},
            key_in_url: keyInUrl,
            confirmation: unlocking ? keyInUrlConfirmation.trim() : null,
            call_via: callVia,
            ...key,
        };
    };

    return (
        <AssistantFormDialog
            idPrefix="assistant-vector-store"
            eyebrow={current ? "Editar banco de vetores" : "Novo banco de vetores"}
            title={current ? current.name : "Cadastrar banco de vetores"}
            description={lion
                ? "O banco do Lion é o pgvector instalado com o servidor. Só o nome pode mudar."
                : "A senha ou chave fica criptografada no Lion e nunca aparece de novo nesta tela."}
            submitLabel={current ? "Salvar banco" : "Cadastrar banco"}
            errorTitle="Banco de vetores não salvo"
            submitDisabled={incomplete}
            onClose={onClose}
            onSubmit={() => onSave(payload())}
        >
            <TextField id="assistant-vector-store-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            {!lion && (
                <>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-vector-store-kind">Tipo</label>
                        <PremiumSelect
                            id="assistant-vector-store-kind"
                            aria-label="Tipo"
                            value={kind}
                            onChange={(event) => changeKind(event.target.value === "http" ? "http" : "postgres")}
                        >
                            <option value="postgres">{KIND_LABELS.postgres}</option>
                            <option value="http">{KIND_LABELS.http}</option>
                        </PremiumSelect>
                        <p className="ui-field__description">
                            {http
                                ? "Qualquer serviço de vetores com API HTTP. O molde abaixo diz como gravar, buscar e apagar."
                                : "Outro servidor PostgreSQL. O banco precisa ter a extensão vector (pgvector) instalada."}
                        </p>
                    </div>
                    {current && current.bases.length > 0 && kind !== current.kind && (
                        <FeedbackBanner
                            tone="warning"
                            title="Banco em uso"
                            message="Não dá para trocar o tipo de um banco que tem bases. Tire o banco das bases antes."
                        />
                    )}
                    <TextField
                        id="assistant-vector-store-url"
                        label={http ? "Endereço base" : "Endereço"}
                        description={http
                            ? "Endereço do serviço. O caminho de cada operação fica no molde."
                            : "Sem senha no endereço. A senha vai no campo Senha, abaixo."}
                        placeholder={http ? "https://servidor:6333" : POSTGRES_PLACEHOLDER}
                        maxLength={300}
                        required
                        autoComplete="off"
                        spellCheck={false}
                        value={baseUrl}
                        error={urlError}
                        onChange={(event) => setBaseUrl(event.target.value)}
                    />
                    <ProviderKeyFields
                        current={keyOwner}
                        choice={keyChoice}
                        credentials={credentials}
                        credentialsError={credentialsError}
                        onChange={setKeyChoice}
                        secretLabel={http ? "Chave de API" : "Senha"}
                        typedHint={http
                            ? "Só se o serviço pedir. No molde, ela entra onde estiver escrito {chave}."
                            : "Senha do usuário do endereço. Deixe vazio se o servidor não pede senha."}
                        fieldHint={http
                            ? "No molde, a chave entra onde estiver escrito {chave}."
                            : "O Lion usa o valor desse campo como senha do usuário do endereço."}
                    />
                    {http && (
                        <>
                            <div className="ui-field">
                                <label className="ui-field__label" htmlFor="assistant-vector-store-call-via">Quem chama o serviço</label>
                                <PremiumSelect
                                    id="assistant-vector-store-call-via"
                                    aria-label="Quem chama o serviço"
                                    value={callVia}
                                    onChange={(event) => setCallVia(event.target.value === "maquinas_ia" ? "maquinas_ia" : "lion")}
                                >
                                    <option value="lion">{CALL_VIA_LABELS.lion}</option>
                                    <option value="maquinas_ia">{CALL_VIA_LABELS.maquinas_ia}</option>
                                </PremiumSelect>
                                <p className="ui-field__description">
                                    Escolha as máquinas de IA quando só elas alcançam o serviço (por exemplo, um serviço na nuvem e o Lion sem internet).
                                </p>
                            </div>
                            <div className="ui-field">
                                <span className="ui-field__label" id="assistant-vector-store-presets-label">Molde pronto</span>
                                {presetsError ? (
                                    <p className="ui-field__description">{presetsError}</p>
                                ) : presets.length === 0 ? (
                                    <p className="ui-field__description">
                                        Ainda não há molde pronto. Comece pelo esqueleto e ajuste caminhos e campos conforme a documentação do serviço.
                                    </p>
                                ) : (
                                    <p className="ui-field__description">Troca o molde abaixo por um ponto de partida editável.</p>
                                )}
                                <div role="group" aria-labelledby="assistant-vector-store-presets-label" className="assistant-provider-presets">
                                    {presets.map((preset) => (
                                        <Button key={preset.id} variant="secondary" size="sm" onClick={() => applyPreset(preset)}>
                                            {`Usar molde ${preset.name}`}
                                        </Button>
                                    ))}
                                    <Button variant="secondary" size="sm" onClick={() => setTemplateText(formatTemplate(HTTP_SKELETON))}>
                                        Usar esqueleto
                                    </Button>
                                </div>
                            </div>
                            <TextAreaField
                                id="assistant-vector-store-template"
                                containerClassName="assistant-provider-template"
                                label="Molde (JSON)"
                                description={TEMPLATE_HELP}
                                required
                                rows={18}
                                spellCheck={false}
                                autoComplete="off"
                                value={templateText}
                                error={parsed.error}
                                onChange={(event) => setTemplateText(event.target.value)}
                            />
                            <Switch
                                label="Permitir chave no endereço"
                                description="Só para serviços que não aceitam a chave em cabeçalho. Deixe desligado sempre que possível."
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
                                        message="No endereço, a chave pode aparecer em logs de proxies, firewalls e do próprio serviço. O Lion esconde a chave nos logs dele, mas não controla os outros. A liberação fica registrada na auditoria."
                                    />
                                    <TextField
                                        id="assistant-vector-store-key-in-url-confirmation"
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
                        </>
                    )}
                </>
            )}
        </AssistantFormDialog>
    );
}

export default function AssistantVectorStoresPanel({ canManage }: { canManage: boolean }) {
    const { confirm, notify } = useInteraction();
    const [editing, setEditing] = useState<VectorStoreItem | "new" | null>(null);
    const [testingId, setTestingId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const [tab, setTab] = useState<"all" | "available" | "unavailable">("all");
    const [query, setQuery] = useState("");
    const stores = useMcpResource(baboonAssistantsApi.listVectorStores, {
        enabled: true,
        errorMessage: "Não foi possível carregar os bancos de vetores.",
    });
    const presets = useMcpResource(baboonAssistantsApi.vectorStoreTemplates, {
        enabled: canManage,
        errorMessage: "Não foi possível carregar os moldes prontos.",
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: canManage,
        errorMessage: "Não foi possível carregar as credenciais do Cofre.",
    });
    const list = stores.data ?? [];

    const openDialog = (target: VectorStoreItem | "new") => {
        void credentials.reload();
        setEditing(target);
    };

    const test = async (item: VectorStoreItem) => {
        setTestingId(item.id);
        setActionError("");
        try {
            const result = await baboonAssistantsApi.testVectorStore(item.id);
            if (String(result.status) === "error") {
                setActionError(result.message || "O banco de vetores não respondeu como esperado.");
            } else {
                notify({ title: "Banco de vetores funcionando", message: result.message, tone: "success" });
            }
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível testar o banco de vetores."));
        } finally {
            setTestingId(null);
        }
    };

    const remove = async (item: VectorStoreItem) => {
        if (item.bases.length > 0) {
            setActionError(`Tire o banco destas bases antes de excluir: ${item.bases.join(", ")}.`);
            return;
        }
        const accepted = await confirm({
            title: "Excluir banco de vetores?",
            description: "O cadastro e a senha ou chave salva serão apagados. Os vetores guardados no próprio banco não são apagados por esta ação.",
            detail: item.name,
            confirmLabel: "Excluir banco",
            tone: "danger",
            requireText: { expected: item.name, label: "Digite o nome do banco para confirmar" },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteVectorStore(item.id);
            stores.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            notify({ title: "Banco de vetores excluído", message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir o banco de vetores."));
        }
    };

    const tabs = [
        { id: "all" as const, label: "Todos", count: list.length },
        { id: "available" as const, label: "Disponíveis", count: list.filter((item) => item.available).length },
        { id: "unavailable" as const, label: "Indisponíveis", count: list.filter((item) => !item.available).length },
    ];
    const term = query.trim().toLocaleLowerCase("pt-BR");
    const visible = list.filter((item) => {
        if (tab === "available" && !item.available) return false;
        if (tab === "unavailable" && item.available) return false;
        return !term || `${item.name} ${item.base_url ?? ""} ${KIND_LABELS[item.kind]}`.toLocaleLowerCase("pt-BR").includes(term);
    });

    return (
        <section className="agent-page-section" aria-label="Bancos de vetores">
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={stores.loading} loadingLabel="Atualizando" onClick={() => void stores.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />Atualizar
                </Button>
                {canManage && (
                    <Button variant="primary" size="sm" onClick={() => openDialog("new")}>
                        <Plus size={15} aria-hidden="true" />Novo banco
                    </Button>
                )}
            </AgentHeaderActions>
            <p className="agent-page-lead">Onde as bases de conhecimento guardam os vetores da busca por significado. Cada base escolhe o seu banco.</p>
            {stores.error && (
                <FeedbackBanner
                    tone="error"
                    title="Bancos de vetores desatualizados"
                    message={stores.error}
                    action={{ label: "Tentar de novo", onClick: stores.reload, busy: stores.loading }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}
            <AgentCatalogBar
                tabsLabel="Situação do banco"
                tabs={tabs}
                activeTab={tab}
                onTabChange={setTab}
                searchLabel="Buscar banco"
                searchPlaceholder="Nome, tipo ou endereço"
                query={query}
                onQueryChange={setQuery}
            />

            {!stores.loading && !stores.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Layers size={20} strokeWidth={1.8} />}
                    title="Nenhum banco de vetores"
                    description={canManage ? "Cadastre um banco para ligar a busca por significado nas bases." : "Ninguém cadastrou um banco de vetores ainda."}
                    action={canManage ? (
                        <Button variant="primary" size="sm" onClick={() => openDialog("new")}>
                            <Plus size={15} aria-hidden="true" />Novo banco
                        </Button>
                    ) : undefined}
                />
            ) : visible.length === 0 && list.length > 0 ? (
                <EmptyState
                    compact
                    icon={<Layers size={20} strokeWidth={1.8} />}
                    title="Nenhum banco encontrado"
                    description="Tente outro nome ou outra aba."
                    action={<Button variant="secondary" size="sm" onClick={() => { setQuery(""); setTab("all"); }}>Limpar filtros</Button>}
                />
            ) : (
                <ul className="agent-grid agent-grid--grid" aria-busy={stores.loading} aria-label="Bancos de vetores">
                    {visible.map((item) => (
                        <AgentCard
                            key={item.id}
                            className="vector-store-card"
                            busy={testingId === item.id}
                            icon={item.kind === "http" ? <Globe size={22} strokeWidth={1.8} /> : <Database size={22} strokeWidth={1.8} />}
                            title={item.name}
                            description={!item.available && item.unavailable_reason
                                ? item.unavailable_reason
                                : item.base_url || "Instalado com o Lion. Não precisa de endereço nem senha."}
                            status={item.available
                                ? { label: "Disponível", tone: "success" }
                                : { label: "Indisponível", tone: "warning" }}
                            flags={item.key_in_url ? [{ label: "Chave no endereço", tone: "warning" }] : undefined}
                            menu={canManage && item.kind !== "lion" ? (
                                <AgentActionMenu
                                    label={`Mais ações de ${item.name}`}
                                    items={[{ label: "Excluir banco", icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => void remove(item) }]}
                                />
                            ) : undefined}
                            details={(
                                <div className="agent-entity__chips">
                                    <AgentChip icon={<Layers size={13} aria-hidden="true" />}>{KIND_LABELS[item.kind]}</AgentChip>
                                    {item.kind === "http" && <AgentChip icon={<Server size={13} aria-hidden="true" />}>{CALL_VIA_LABELS[item.call_via]}</AgentChip>}
                                    {item.kind !== "lion" && <AgentChip icon={<KeyRound size={13} aria-hidden="true" />}>{keyLabel(item)}</AgentChip>}
                                    <AgentChip icon={<BookOpen size={13} aria-hidden="true" />} title={item.bases.join(", ") || undefined}>
                                        {item.bases.length > 0 ? `${item.bases.length} base(s)` : "Nenhuma base usa"}
                                    </AgentChip>
                                </div>
                            )}
                            primary={canManage ? (
                                <Button variant="secondary" size="sm" busy={testingId === item.id} loadingLabel="Testando" onClick={() => void test(item)}>
                                    <Plug size={15} aria-hidden="true" />Testar conexão
                                </Button>
                            ) : undefined}
                            actions={canManage ? (
                                <IconButton
                                    size="sm"
                                    label={`Editar ${item.name}`}
                                    tooltip="Editar"
                                    icon={<Pencil size={15} aria-hidden="true" />}
                                    onClick={() => openDialog(item)}
                                />
                            ) : undefined}
                        />
                    ))}
                </ul>
            )}

            {editing && (
                <VectorStoreDialog
                    current={editing === "new" ? null : editing}
                    presets={presets.data ?? []}
                    presetsError={presets.error}
                    credentials={credentials.data}
                    credentialsError={credentials.error}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createVectorStore(payload)
                            : await baboonAssistantsApi.updateVectorStore(editing.id, payload);
                        stores.replace((current) => {
                            const others = (current ?? []).filter((entry) => entry.id !== saved.id);
                            return [...others, saved].sort((a, b) => {
                                if (a.kind === "lion" || b.kind === "lion") return a.kind === "lion" ? -1 : 1;
                                return a.name.localeCompare(b.name, "pt-BR");
                            });
                        });
                        setEditing(null);
                        notify({ title: editing === "new" ? "Banco de vetores cadastrado" : "Banco de vetores salvo", message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
