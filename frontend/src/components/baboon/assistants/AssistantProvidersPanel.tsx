// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "PROVEDORES DE IA"
// ============================================================
//
// AIConnections:view vê, sem a chave; AIConnections:manage cria,
// testa, edita e exclui. Cadastro da IA que escreve as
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
//
// Uso "Embeddings": o provedor transforma texto em vetores para a
// busca por significado das bases de conhecimento. O molde é outro
// (pedido/resposta.vetores) e o provedor não aparece nos agentes.
//
// Uso "Documentos": o provedor recebe um PDF e devolve o texto
// (pedido/resposta.texto). Ele é escolhido em Configurações,
// "Leitura de PDF", e não aparece nos agentes.
// ============================================================

import { Cloud, FileText, KeyRound, Layers, Pencil, Plug, PlugZap, Plus, RefreshCw, Server, Sparkles, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    GlobalVariableOption,
    ProviderItem,
    ProviderPurpose,
    ProviderSave,
    ProviderTemplate,
    ProviderTemplatePreset,
    VaultCredentialOption,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button, IconButton } from "../../ui/Button";
import PremiumSelect from "../../ui/PremiumSelect";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { TextAreaField } from "../../ui/TextAreaField";
import { Switch } from "../../ui/Switch";
import { TextField } from "../../ui/TextField";
import { AgentActionMenu, AgentCard, AgentCatalogBar, AgentChip, AgentHeaderActions } from "./agentUi";
import AssistantFormDialog from "./AssistantFormDialog";
import { formatAssistantDate } from "./assistantFormat";
import { ProviderKeyFields, VariableInsert } from "./ProviderFieldSources";
import { initialKeyChoice, keyChoiceIncomplete } from "./providerKeyChoice";
import { formatTemplate, KEY_IN_URL_CONFIRMATION, keyInUrlWord, parseTemplate } from "./templateJson";
import { intlLocale, t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const DEFAULT_MODEL = "claude-opus-5-5";
const GLOBAL_VARIABLE = /\{\{\s*global\s*:[^{}]*\}\}/i;
const MAX_MODEL_OPTIONS = 200;

const PURPOSE_LABELS: Record<ProviderPurpose, string> = {
    get conversa() { return t("Conversa (responde nos agentes)"); },
    get embeddings() { return t("Embeddings (busca por significado nas bases)"); },
    get documentos() { return t("Documentos (lê o texto de PDFs)"); },
};

const PURPOSE_HELP: Record<ProviderPurpose, string> = {
    get conversa() { return t("Escreve as respostas dos agentes. Aparece na escolha do provedor do agente."); },
    get embeddings() { return t("Transforma os trechos dos documentos e as perguntas em vetores. Aparece só na configuração das bases de conhecimento, não nos agentes."); },
    get documentos() { return t("Recebe um PDF e devolve o texto dele. Aparece em Configurações, na Leitura de PDF, não nos agentes. O PDF inteiro é enviado a este provedor."); },
};

const MODEL_HELP: Record<ProviderPurpose, string> = {
    get conversa() { return t("Nome do modelo no provedor. Ex.: claude-opus-5-5, gpt-5, llama3.1"); },
    get embeddings() { return t("Nome do modelo de embeddings no provedor, como está na documentação dele."); },
    get documentos() { return t("Nome do modelo de leitura no provedor, como está na documentação dele."); },
};

const PURPOSE_ICONS: Record<ProviderPurpose, ReactNode> = {
    conversa: <PlugZap size={22} strokeWidth={1.8} />,
    embeddings: <Layers size={22} strokeWidth={1.8} />,
    documentos: <FileText size={22} strokeWidth={1.8} />,
};

const TEMPLATE_HELP: Record<ProviderPurpose, string> = {
    get conversa() { return t("Como montar o pedido (pedido, mensagens, ferramenta) e onde ler a resposta (resposta). Variáveis como {{modelo}} e {{mensagens}} são preenchidas pelo Lion; {{global:NOME}} usa uma Variável global e pode ficar no meio de um texto. {chave} vai nos cabeçalhos; depois do ? em pedido.caminho só com a opção abaixo ligada. Valores fixos depois do ? são aceitos, ex.: /chat/completions?api-version=2024-10-21. Em sessao, os passos são livres: crie quantos quiser, com o nome, o método e o caminho que o provedor pedir, e diga em momentos quais rodam ao abrir, perguntar, ouvir, aprovar, negar e encerrar."); },
    get embeddings() { return t("Como pedir os vetores de uma lista de textos: pedido (metodo, caminho, cabecalhos, corpo e, se o provedor quiser um objeto por texto, item), resposta.vetores (onde estão os vetores, ex.: data[*].embedding), lote_maximo (textos por pedido) e tipos (documento e pergunta, se o provedor diferencia). No corpo: {{modelo}}, {{textos}}, {{tipo}} e {{dimensoes}}; no item: {{texto}}, {{tipo}}, {{modelo}} e {{dimensoes}}. {chave} vai nos cabeçalhos."); },
    get documentos() { return t("Como enviar o PDF e onde ler o texto: pedido (metodo, caminho, cabecalhos e corpo) e resposta.texto (um texto só ou uma lista com um texto por página, ex.: pages[*].markdown). No corpo: {{documento}} é o PDF em base64, {{documento_data_url}} é o mesmo como data:application/pdf;base64, {{tipo_mime}} e {{modelo}}. {chave} vai nos cabeçalhos. Se o provedor aceita o PDF e só entrega o texto depois, inclua a seção espera: onde vem o endereço para acompanhar (cabecalho da resposta, campo do JSON, ou caminho com {id} mais o campo id), status (campo do andamento), pronto e falhou (valores que encerram), resultado (caminho com {id}, só se o texto vier em outro endereço), intervalo_segundos e tempo_maximo_segundos (até 1800). Com espera, resposta.texto vale para a resposta final. O acompanhamento precisa ficar no mesmo endereço base."); },
};

// Ponto de partida quando não há molde pronto de embeddings: só a forma, para editar.
const EMBEDDINGS_SKELETON: ProviderTemplate = {
    pedido: {
        metodo: "POST",
        caminho: "/embeddings",
        cabecalhos: { Authorization: "Bearer {chave}" },
        corpo: { model: "{{modelo}}", input: "{{textos}}" },
    },
    resposta: { vetores: "data[*].embedding", erro_mensagem: "error.message" },
    lote_maximo: 100,
};

// Ponto de partida de documentos: só a forma, para editar.
const DOCUMENTS_SKELETON: ProviderTemplate = {
    pedido: {
        metodo: "POST",
        caminho: "/ocr",
        cabecalhos: { Authorization: "Bearer {chave}" },
        corpo: { model: "{{modelo}}", document: { type: "document_url", document_url: "{{documento_data_url}}" } },
    },
    resposta: { texto: "pages[*].markdown", erro_mensagem: "error.message" },
};

// Para o provedor que aceita o PDF e entrega o texto depois.
const DOCUMENTS_WAIT_SKELETON: ProviderTemplate = {
    pedido: {
        metodo: "POST",
        caminho: "/jobs",
        cabecalhos: { Authorization: "Bearer {chave}" },
        corpo: { model: "{{modelo}}", document: "{{documento}}" },
    },
    espera: {
        caminho: "/jobs/{id}",
        id: "id",
        status: "status",
        pronto: ["succeeded"],
        falhou: ["failed"],
        intervalo_segundos: 3,
        tempo_maximo_segundos: 600,
    },
    resposta: { texto: "pages[*].text", erro_mensagem: "error.message" },
};

const DOCUMENT_EXAMPLES = [
    { get label() { return t("Usar exemplo: responde na hora"); }, template: DOCUMENTS_SKELETON },
    { get label() { return t("Usar exemplo: responde depois"); }, template: DOCUMENTS_WAIT_SKELETON },
];

const SKELETONS: Record<ProviderPurpose, ProviderTemplate | undefined> = {
    conversa: undefined,
    embeddings: EMBEDDINGS_SKELETON,
    documentos: DOCUMENTS_SKELETON,
};

// Um modelo por linha; sem linhas vazias e sem repetir.
function parseModelOptions(text: string): string[] {
    const seen = new Set<string>();
    for (const line of text.split(/\r?\n/)) {
        const value = line.trim();
        if (value) seen.add(value);
    }
    return [...seen];
}

// O endereço com variável é conferido pelo servidor, que sabe o valor.
function addressError(address: string): string {
    const text = address.trim();
    if (!text || GLOBAL_VARIABLE.test(text) || /^https?:\/\/[^\s]+$/i.test(text)) return "";
    return t("Use um endereço que comece com http:// ou https://.");
}

// Cursor do campo; sem cursor conhecido, o fim do texto.
function insertAt(text: string, piece: string, start: number | null): string {
    const position = start === null ? text.length : Math.min(start, text.length);
    return text.slice(0, position) + piece + text.slice(position);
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
    if (!template) return t("Molde atual: ainda não é um JSON válido.");
    const match = presets.find((preset) => sameJson(preset.template, template));
    return match
        ? t("Molde atual: igual ao molde pronto {name}.", { name: match.name })
        : t("Molde atual: personalizado (diferente dos moldes prontos). É este texto que o Lion usa.");
}

function ProviderDialog({
    current,
    presets,
    presetsError,
    credentials,
    credentialsError,
    variables,
    showModelOptions,
    onSave,
    onClose,
}: {
    current: ProviderItem | null;
    presets: ProviderTemplatePreset[];
    presetsError: string;
    credentials: VaultCredentialOption[] | null;
    credentialsError: string;
    variables: GlobalVariableOption[];
    showModelOptions: boolean;
    onSave: (payload: ProviderSave) => Promise<void>;
    onClose: () => void;
}) {
    const [purpose, setPurpose] = useState<ProviderPurpose>(current?.purpose ?? "conversa");
    const purposePresets = presets.filter((preset) => (preset.purpose ?? "conversa") === purpose);
    const first = purposePresets[0];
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
    const [modelOptionsText, setModelOptionsText] = useState((current?.model_options ?? []).join("\n"));
    const [fetchingModels, setFetchingModels] = useState(false);
    const [fetchModelsError, setFetchModelsError] = useState("");
    const [fetchModelsInfo, setFetchModelsInfo] = useState("");
    const modelOptions = parseModelOptions(modelOptionsText);
    const modelOptionsError = modelOptions.length > MAX_MODEL_OPTIONS ? t("Use no máximo {MAX_MODEL_OPTIONS} modelos.", { MAX_MODEL_OPTIONS }) : "";

    // Busca no provedor salvo e junta na lista, sem apagar o que foi digitado.
    const fetchModels = async () => {
        if (!current) return;
        setFetchingModels(true);
        setFetchModelsError("");
        setFetchModelsInfo("");
        try {
            const found = await baboonAssistantsApi.fetchProviderModels(current.id);
            const merged = parseModelOptions([modelOptionsText, ...found.map((entry) => entry.id)].join("\n"));
            const added = merged.length - modelOptions.length;
            setModelOptionsText(merged.join("\n"));
            setFetchModelsInfo(t("{total} modelos encontrados; {added} novos na lista. Revise e salve o provedor.", { total: found.length, added }));
        } catch (err) {
            setFetchModelsError(getApiErrorMessage(err, t("Não foi possível buscar os modelos.")));
        } finally {
            setFetchingModels(false);
        }
    };
    // Já liberada antes: editar não pede de novo.
    const unlocking = keyInUrl && !current?.key_in_url;
    const keyInUrlConfirmed = !unlocking || keyInUrlConfirmation.trim() === keyInUrlWord();
    const urlError = addressError(baseUrl);
    const parsed = parseTemplate(templateText);
    const templateError = parsed.error;
    const incomplete = !name.trim() || !model.trim() || !baseUrl.trim() || Boolean(urlError) || !parsed.template
        || !keyInUrlConfirmed || keyChoiceIncomplete(keyChoice, credentials)
        || (showModelOptions && purpose !== "documentos" && Boolean(modelOptionsError));

    // Trocar o uso troca o molde (o de conversa não serve para vetores e vice-versa).
    const changePurpose = (next: ProviderPurpose) => {
        if (next === purpose) return;
        setPurpose(next);
        const starter = presets.find((preset) => (preset.purpose ?? "conversa") === next);
        const sameAsSaved = current && (current.purpose ?? "conversa") === next;
        setTemplateText(formatTemplate(sameAsSaved ? current.template : starter?.template ?? SKELETONS[next]));
        setTemplateCaret(null);
        if (next !== "conversa") {
            setActs(false);
            if (model === DEFAULT_MODEL) setModel("");
        }
        if (!sameAsSaved && starter && (!baseUrl.trim() || presets.some((entry) => entry.base_url === baseUrl.trim()))) {
            setBaseUrl(starter.base_url);
        }
    };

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
            eyebrow={current ? t("Editar provedor") : t("Novo provedor")}
            title={current ? current.name : t("Cadastrar provedor de IA")}
            description={t("A chave fica criptografada no Lion e nunca aparece de novo nesta tela.")}
            submitLabel={current ? t("Salvar provedor") : t("Cadastrar provedor")}
            errorTitle={t("Provedor não salvo")}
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
                confirmation: unlocking ? KEY_IN_URL_CONFIRMATION : null,
                acts: purpose === "conversa" ? acts : false,
                purpose,
                // Chave das telas desligada: não manda a lista, o Lion mantém a salva.
                ...(showModelOptions && purpose !== "documentos" ? { model_options: modelOptions } : {}),
            })}
        >
            <FeedbackBanner
                tone="info"
                title={t("Dentro ou fora da empresa")}
                message={t("Se o endereço for de um servidor da sua rede, os dados não saem da empresa. Se for da internet, as perguntas e os trechos das fontes são enviados a esse serviço. Depois de salvar, a lista mostra qual é o caso.")}
            />
            <TextField id="assistant-provider-name" label={t("Nome")} maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-provider-purpose">{t("Uso")}</label>
                <PremiumSelect
                    id="assistant-provider-purpose"
                    aria-label={t("Uso")}
                    value={purpose}
                    onChange={(event) => changePurpose(event.target.value as ProviderPurpose)}
                >
                    <option value="conversa">{PURPOSE_LABELS.conversa}</option>
                    <option value="embeddings">{PURPOSE_LABELS.embeddings}</option>
                    <option value="documentos">{PURPOSE_LABELS.documentos}</option>
                </PremiumSelect>
                <p className="ui-field__description">
                    {PURPOSE_HELP[purpose]}
                </p>
            </div>
            <TextField
                id="assistant-provider-url"
                label={t("Endereço base")}
                description={t("O começo do endereço da API. O molde diz o caminho depois dele. Ex.: https://api.anthropic.com/v1 ou http://servidor-ia:11434/v1")}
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
                fieldLabel={t("Endereço base")}
                variables={variables}
                onInsert={(text) => setBaseUrl((value) => insertAt(value, text, urlCaret))}
            />
            {GLOBAL_VARIABLE.test(baseUrl) && (
                <p className="ui-field__description">
                    {t("Se a variável passar a apontar para outro servidor, o Lion para de enviar até você abrir este provedor e salvar de novo. Assim a chave nunca vai para um servidor que ninguém confirmou.")}
                </p>
            )}
            <TextField
                id="assistant-provider-model"
                label={t("Modelo")}
                description={MODEL_HELP[purpose]}
                maxLength={80}
                required
                spellCheck={false}
                value={model}
                onChange={(event) => setModel(event.target.value)}
                onSelect={(event) => setModelCaret(event.currentTarget.selectionStart)}
            />
            <VariableInsert
                id="assistant-provider-model-variable"
                fieldLabel={t("Modelo")}
                variables={variables}
                onInsert={(text) => setModel((value) => insertAt(value, text, modelCaret))}
            />
            {showModelOptions && purpose !== "documentos" && (
                <div className="assistant-model-options">
                    <TextAreaField
                        id="assistant-provider-model-options"
                        label={purpose === "embeddings" ? t("Modelos que as bases podem escolher") : t("Modelos que os agentes podem escolher")}
                        description={purpose === "embeddings"
                            ? t("Um por linha. Vazio: as bases usam só o modelo acima.")
                            : t("Um por linha. Vazio: os agentes usam só o modelo acima. O agente pode também digitar outro nome.")}
                        rows={4}
                        spellCheck={false}
                        value={modelOptionsText}
                        error={modelOptionsError}
                        onChange={(event) => setModelOptionsText(event.target.value)}
                    />
                    {current ? (
                        <div className="assistant-model-options__fetch">
                            <Button
                                variant="secondary"
                                size="sm"
                                busy={fetchingModels}
                                loadingLabel={t("Buscando modelos")}
                                onClick={() => void fetchModels()}
                            >
                                <RefreshCw aria-hidden="true" size={15} />
                                {t("Buscar modelos no provedor")}
                            </Button>
                            <p className="ui-field__description">
                                {t("Usa o molde e a chave já salvos (seção \"modelos\" do molde) e só junta à lista; nada muda até salvar.")}
                            </p>
                        </div>
                    ) : (
                        <p className="ui-field__description">{t("Salve o provedor para poder buscar a lista no próprio provedor.")}</p>
                    )}
                    {fetchModelsError && (
                        <FeedbackBanner tone="error" title={t("Busca não feita")} message={fetchModelsError} onDismiss={() => setFetchModelsError("")} />
                    )}
                    {fetchModelsInfo && <p className="ui-field__description" role="status">{fetchModelsInfo}</p>}
                </div>
            )}
            <ProviderKeyFields
                current={current}
                choice={keyChoice}
                credentials={credentials}
                credentialsError={credentialsError}
                onChange={setKeyChoice}
            />
            <div className="ui-field">
                <span className="ui-field__label" id="assistant-provider-presets-label">{t("Molde pronto")}</span>
                <p className="ui-field__description">
                    {t("Troca o molde abaixo por um ponto de partida. Os botões não ficam marcados: o Lion guarda e usa só o texto do molde. Depois você pode editar qualquer campo.")}
                </p>
                <p className="ui-field__description" role="status" aria-live="polite">
                    {templateOrigin(parsed.template, purposePresets)}
                </p>
                {presetsError ? (
                    <p className="ui-field__description">{presetsError}</p>
                ) : purposePresets.length === 0 && purpose === "documentos" ? (
                    <>
                        <p className="ui-field__description">
                            {t("Os exemplos são só a forma. Troque caminhos, campos e valores conforme a documentação do provedor.")}
                        </p>
                        <div role="group" aria-labelledby="assistant-provider-presets-label" className="assistant-provider-presets">
                            {DOCUMENT_EXAMPLES.map((example) => (
                                <Button key={example.label} variant="secondary" size="sm" onClick={() => setTemplateText(formatTemplate(example.template))}>
                                    {example.label}
                                </Button>
                            ))}
                        </div>
                    </>
                ) : purposePresets.length === 0 ? (
                    <p className="ui-field__description">
                        {t("Ainda não há molde pronto para este uso. Escreva o molde abaixo conforme a documentação do provedor.")}
                    </p>
                ) : (
                    <div role="group" aria-labelledby="assistant-provider-presets-label" className="assistant-provider-presets">
                        {purposePresets.map((preset) => (
                            <Button key={preset.id} variant="secondary" size="sm" onClick={() => applyPreset(preset)}>
                                {t("Usar molde {name}", { name: preset.name })}
                            </Button>
                        ))}
                    </div>
                )}
            </div>
            <TextAreaField
                id="assistant-provider-template"
                containerClassName="assistant-provider-template"
                label={t("Molde (JSON)")}
                description={TEMPLATE_HELP[purpose]}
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
                fieldLabel={t("Molde")}
                variables={variables}
                disabledReason={templateCaret === null ? t("Clique antes no ponto do molde, dentro das aspas, onde a variável deve entrar.") : undefined}
                onInsert={(text) => setTemplateText((value) => insertAt(value, text, templateCaret))}
            />
            {purpose === "conversa" && (
                <Switch
                    label={t("Este provedor age")}
                    description={t("Ligue se o provedor pode pedir para fazer ações (clicar, digitar, enviar). Só agentes com Pode agir ligado usam este provedor, e cada ação espera Aprovar ou Negar de quem conversa.")}
                    checked={acts}
                    onChange={(event) => setActs(event.target.checked)}
                />
            )}
            {purpose === "conversa" && acts && !parsed.template?.sessao && (
                <FeedbackBanner
                    tone="info"
                    title={t("Molde sem a seção sessao")}
                    message={t("Aprovar e Negar só aparecem com molde de sessão (por exemplo, o molde pronto de agentes). Com este molde, o agente só responde.")}
                />
            )}
            <Switch
                label={t("Permitir chave no endereço")}
                description={t("Só para provedores que não aceitam a chave em cabeçalho. Deixe desligado sempre que possível.")}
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
                        title={t("A chave pode ficar gravada em logs e proxies")}
                        message={t("No endereço, a chave pode aparecer em logs de proxies, firewalls e do próprio provedor. O Lion esconde a chave nos logs dele, mas não controla os outros. A liberação fica registrada na auditoria.")}
                    />
                    <TextField
                        id="assistant-provider-key-in-url-confirmation"
                        label={t("Digite {word} para confirmar", { word: keyInUrlWord() })}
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

// showModelOptions: só com a chave "Telas novas de Agentes" ligada.
export default function AssistantProvidersPanel({ canManage, showModelOptions = false }: { canManage: boolean; showModelOptions?: boolean }) {
    const { confirm, notify } = useInteraction();
    const providers = useMcpResource(baboonAssistantsApi.listProviders, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os provedores."),
    });
    const [editing, setEditing] = useState<ProviderItem | "new" | null>(null);
    const [testingId, setTestingId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    // Fica na tela até fechar: o provedor pode responder com outro nome de modelo.
    const [tested, setTested] = useState<{ item: ProviderItem; requested: string; used: string } | null>(null);
    const [tab, setTab] = useState<"all" | ProviderPurpose>("all");
    const [query, setQuery] = useState("");
    const presets = useMcpResource(baboonAssistantsApi.providerTemplates, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar os moldes prontos."),
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar as credenciais do Cofre."),
    });
    const variables = useMcpResource(baboonAssistantsApi.listGlobalVariables, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar as variáveis globais."),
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
        setTested(null);
        try {
            const result = await baboonAssistantsApi.testProvider(item.id, item.purpose);
            if (result.model_used) {
                setTested({
                    item,
                    requested: result.model_requested ?? result.model_used,
                    used: result.model_used,
                });
            }
            notify({ title: t("Conexão funcionando"), message: result.message, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível testar a conexão.")));
        } finally {
            setTestingId(null);
        }
    };

    const remove = async (item: ProviderItem) => {
        const accepted = await confirm({
            title: t("Excluir provedor?"),
            description: t("A chave salva será apagada. Agentes que usam este provedor ficam sem IA e deixam de responder até você escolher outro."),
            detail: item.name,
            confirmLabel: t("Excluir provedor"),
            tone: "danger",
            requireText: { expected: item.name, label: t("Digite o nome do provedor para confirmar") },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteProvider(item.id);
            providers.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            setTested((current) => (current?.item.id === item.id ? null : current));
            notify({ title: t("Provedor excluído"), message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, t("Não foi possível excluir o provedor.")));
        }
    };

    const purposeOf = (item: ProviderItem): ProviderPurpose => item.purpose ?? "conversa";
    const tabs = [
        { id: "all" as const, label: t("Todos"), count: list.length },
        { id: "conversa" as const, label: t("Respostas"), count: list.filter((item) => purposeOf(item) === "conversa").length },
        { id: "embeddings" as const, label: t("Embeddings"), count: list.filter((item) => purposeOf(item) === "embeddings").length },
        { id: "documentos" as const, label: t("Documentos"), count: list.filter((item) => purposeOf(item) === "documentos").length },
    ];
    const term = query.trim().toLocaleLowerCase();
    const visible = list.filter((item) => {
        if (tab !== "all" && purposeOf(item) !== tab) return false;
        return !term || `${item.name} ${item.model} ${item.base_url ?? ""}`.toLocaleLowerCase().includes(term);
    });
    const keyLabel = (item: ProviderItem) => (item.vault_field_name
        ? t("Chave: credencial {vault_credential_name}, campo {vault_field_name}", { vault_credential_name: item.vault_credential_name ?? t("excluída"), vault_field_name: item.vault_field_name })
        : item.has_api_key ? t("Chave salva") : t("Sem chave"));

    return (
        <section className="agent-page-section" aria-label={t("Provedores de IA")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={providers.loading} loadingLabel={t("Atualizando")} onClick={() => void providers.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
                {canManage && (
                    <Button variant="primary" size="sm" disabled={presets.loading && !presets.data} onClick={() => openDialog("new")}>
                        <Plus size={15} aria-hidden="true" />{t("Novo provedor")}
                    </Button>
                )}
            </AgentHeaderActions>
            <p className="agent-page-lead">{t("A IA do Lion: chama as funções das fontes e escreve a resposta. Fontes do tipo Responde sozinha não usam provedor; a chave delas fica no Cofre.")}</p>
            {providers.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Provedores desatualizados")}
                    message={providers.error}
                    action={{ label: t("Tentar de novo"), onClick: providers.reload, busy: providers.loading }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title={t("Ação não concluída")} message={actionError} onDismiss={() => setActionError("")} />}
            {tested && (
                <FeedbackBanner
                    tone="success"
                    title={t("{name}: conexão funcionando", { name: tested.item.name })}
                    message={t("Modelo pedido: {requested}. Modelo usado: {used}.", { requested: tested.requested, used: tested.used })}
                    onDismiss={() => setTested(null)}
                />
            )}
            <AgentCatalogBar
                tabsLabel={t("Uso do provedor")}
                tabs={tabs}
                activeTab={tab}
                onTabChange={setTab}
                searchLabel={t("Buscar provedor")}
                searchPlaceholder={t("Nome, modelo ou endereço")}
                query={query}
                onQueryChange={setQuery}
            />

            {!providers.loading && !providers.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<PlugZap size={20} strokeWidth={1.8} />}
                    title={t("Nenhum provedor")}
                    description={canManage ? t("Cadastre um provedor para poder publicar agentes.") : t("Ninguém cadastrou um provedor ainda.")}
                    action={canManage ? (
                        <Button variant="primary" size="sm" disabled={presets.loading && !presets.data} onClick={() => openDialog("new")}>
                            <Plus size={15} aria-hidden="true" />{t("Novo provedor")}
                        </Button>
                    ) : undefined}
                />
            ) : visible.length === 0 && list.length > 0 ? (
                <EmptyState
                    compact
                    icon={<PlugZap size={20} strokeWidth={1.8} />}
                    title={t("Nenhum provedor encontrado")}
                    description={t("Tente outro nome ou outra aba.")}
                    action={<Button variant="secondary" size="sm" onClick={() => { setQuery(""); setTab("all"); }}>{t("Limpar filtros")}</Button>}
                />
            ) : (
                <ul className="agent-grid agent-grid--grid" aria-busy={providers.loading} aria-label={t("Provedores de IA")}>
                    {visible.map((item) => {
                        const flags = [
                            ...(item.key_in_url ? [{ label: t("Chave no endereço"), tone: "warning" as const }] : []),
                            ...(item.acts ? [{ label: t("Age"), tone: "warning" as const }] : []),
                        ];
                        return (
                            <AgentCard
                                key={item.id}
                                className="provider-card"
                                busy={testingId === item.id}
                                icon={PURPOSE_ICONS[purposeOf(item)]}
                                title={item.name}
                                description={item.base_url || t("Atualizado em {updated_at}", { updated_at: formatAssistantDate(item.updated_at) })}
                                extra={item.config_error ? <p className="assistant-provider-problem">{serverText(item.config_error)}</p> : undefined}
                                status={item.config_error
                                    ? { label: t("Precisa de ajuste"), tone: "warning" }
                                    : item.has_api_key || item.vault_field_name
                                        ? { label: t("Pronto"), tone: "success" }
                                        : { label: t("Sem chave"), tone: "neutral" }}
                                flags={flags.length > 0 ? flags : undefined}
                                menu={canManage ? (
                                    <AgentActionMenu
                                        label={t("Mais ações de {name}", { name: item.name })}
                                        items={[{ label: t("Excluir provedor"), icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => void remove(item) }]}
                                    />
                                ) : undefined}
                                details={(
                                    <div className="agent-entity__chips">
                                        <AgentChip icon={<Sparkles size={13} aria-hidden="true" />} title={item.model}>{item.model}</AgentChip>
                                        <AgentChip icon={item.runs_in_cloud ? <Cloud size={13} aria-hidden="true" /> : <Server size={13} aria-hidden="true" />}>
                                            {item.runs_in_cloud ? t("Roda na nuvem") : t("Na rede da empresa")}
                                        </AgentChip>
                                        <AgentChip icon={<KeyRound size={13} aria-hidden="true" />} title={keyLabel(item)}>{keyLabel(item)}</AgentChip>
                                        {purposeOf(item) === "embeddings" && <AgentChip icon={<Layers size={13} aria-hidden="true" />}>{t("Embeddings")}</AgentChip>}
                                        {purposeOf(item) === "documentos" && <AgentChip icon={<FileText size={13} aria-hidden="true" />}>{t("Documentos")}</AgentChip>}
                                    </div>
                                )}
                                primary={canManage ? (
                                    <Button variant="secondary" size="sm" busy={testingId === item.id} loadingLabel={t("Testando")} onClick={() => void test(item)}>
                                        <Plug size={15} aria-hidden="true" />{t("Testar conexão")}
                                    </Button>
                                ) : undefined}
                                actions={canManage ? (
                                    <IconButton
                                        size="sm"
                                        label={t("Editar {name}", { name: item.name })}
                                        tooltip={t("Editar")}
                                        icon={<Pencil size={15} aria-hidden="true" />}
                                        onClick={() => openDialog(item)}
                                    />
                                ) : undefined}
                            />
                        );
                    })}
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
                    showModelOptions={showModelOptions}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createProvider(payload)
                            : await baboonAssistantsApi.updateProvider(editing.id, payload);
                        providers.replace((current) => {
                            const others = (current ?? []).filter((entry) => entry.id !== saved.id);
                            return [...others, saved].sort((a, b) => a.name.localeCompare(b.name, intlLocale()));
                        });
                        setEditing(null);
                        notify({ title: editing === "new" ? t("Provedor cadastrado") : t("Provedor salvo"), message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
