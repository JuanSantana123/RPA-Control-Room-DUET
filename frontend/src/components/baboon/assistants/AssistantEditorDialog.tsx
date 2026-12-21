// ============================================================
// SAVANNAZ BABOON - AGENTES - EDITOR NOVO (7 SEÇÕES)
// ============================================================
//
// Só aparece com a chave "Telas novas de Agentes" ligada; com ela
// desligada fica o formulário de antes (7 passos).
//
// Seções: Identidade, Instruções, Modelo e saída, Conhecimento,
// Ferramentas, Dispositivos e Proteções. Os botões do topo levam
// até cada seção. Salvar muda só o rascunho; "Salvar e testar"
// salva e abre o teste do rascunho.
//
// Modelo: vazio usa o modelo do provedor. A lista vem do cadastro
// do provedor; "Outro" aceita qualquer nome. Criatividade só vale
// se o molde do provedor usar {{criatividade}}.
// Saída em JSON: o Lion confere o objeto (e o esquema, se houver)
// e pede 1 conserto à IA. Provedor de sessão não devolve JSON
// conferido, então o JSON fica bloqueado nele.
// Proteções: só quem gerencia muda; vazio ou igual ao padrão
// grava "usa o padrão". O servidor confere tudo de novo.
// Responsável: só vai no pedido quando muda (o servidor mantém o
// atual, mesmo que a pessoa tenha sido desativada depois).
// Bases de conhecimento: a lista mostra as que você lê; uma base já
// ligada que você não lê continua ligada e aparece para desmarcar.
// Servidores MCP: marcar ferramentas liga o servidor; a lista vem
// sem comando, URL nem login. Servidor excluído bloqueia o salvar
// até ser desmarcado.
// ============================================================

import { useState, type ReactNode } from "react";

import type {
    AiDeviceOption,
    AssistantAdminItem,
    AssistantSave,
    ChatFilesMode,
    FallbackProvider,
    FolderItem,
    KnowledgeBaseItem,
    McpServerOption,
    McpToolLink,
    MemoryMode,
    OutputFormat,
    ProviderItem,
    RoleOption,
    SourceItem,
    UserOption,
} from "../../../types/baboonAssistants";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import AssistantFallbackProviders from "./AssistantFallbackProviders";
import ContentFilterFields from "./ContentFilterFields";
import { contentFilterDraftError, termsFromText, termsToText, type ContentFilterDraft } from "./contentFilter";
import { TextField } from "../../ui/TextField";
import { AGENT_ICONS } from "./agentIconCatalog";
import { fallbackProvidersError, isSessionProvider } from "./fallbackProviders";
import { folderOptions, folderPath, formatFolderPath } from "./assistantFolders";
import {
    AI_ROLE_LABELS,
    CAN_ACT_CONFIRMATION,
    canActWord,
    CREATIVITY_MAX,
    CREATIVITY_MIN,
    dataWarning,
    GUARDRAILS_MAX_CHARS,
    HISTORY_MAX_CHARS,
    HISTORY_MIN_CHARS,
    MEMORY_TURNS_DEFAULT,
    MEMORY_TURNS_MAX,
    STARTER_PROMPT_MAX_CHARS,
    STARTER_PROMPTS_MAX,
    TOOL_RESULT_MAX_CHARS,
    TOOL_RESULT_MIN_CHARS,
    formatOutputSchema,
    guardrailsPayload,
    optionalNumber,
    optionalNumberError,
    parseCreativity,
    parseOutputSchema,
    sourceAnswersAlone,
    starterPromptsError,
    starterPromptsPayload,
} from "./assistantEditorRules";
import AssistantFormDialog from "./AssistantFormDialog";
import { CheckList } from "./AssistantFormParts";
import { SOURCE_MODE_LABELS } from "./assistantFormat";
import McpToolPicker from "./McpToolPicker";
import { t } from "../../../i18n/index.ts";

const OTHER_MODEL = "__other__";

const SECTIONS = [
    { key: "identity", get title() { return t("Identidade"); } },
    { key: "instructions", get title() { return t("Instruções"); } },
    { key: "model", get title() { return t("Modelo e saída"); } },
    { key: "knowledge", get title() { return t("Conhecimento"); } },
    { key: "tools", get title() { return t("Ferramentas"); } },
    { key: "devices", get title() { return t("Dispositivos"); } },
    { key: "protections", get title() { return t("Proteções"); } },
] as const;

type SectionKey = (typeof SECTIONS)[number]["key"];

function sectionId(key: SectionKey): string {
    return `assistant-editor-${key}`;
}

function EditorSection({ sectionKey, number, hint, children }: { sectionKey: SectionKey; number: number; hint?: string; children: ReactNode }) {
    const title = SECTIONS.find((section) => section.key === sectionKey)?.title ?? "";
    return (
        <section className="assistant-step assistant-editor__section" aria-labelledby={`${sectionId(sectionKey)}-title`}>
            <h3 className="assistant-step__title" id={`${sectionId(sectionKey)}-title`} tabIndex={-1}>
                <span className="assistant-step__number" aria-hidden="true">{number}</span>
                {title}
            </h3>
            {hint && <p className="assistant-step__hint">{hint}</p>}
            {children}
        </section>
    );
}

function usesCreativity(provider: ProviderItem | null): boolean {
    return Boolean(provider && JSON.stringify(provider.template ?? {}).includes("criatividade"));
}

function initialModelChoice(model: string, provider: ProviderItem | null): { select: string; other: string } {
    if (!model) return { select: "", other: "" };
    if (provider?.model_options.includes(model)) return { select: model, other: "" };
    return { select: OTHER_MODEL, other: model };
}

export interface EditorSaveOptions {
    thenTest: boolean;
}

export default function AssistantEditorDialog({
    current,
    initialFolderId,
    roles,
    providers,
    sources,
    folders,
    aiDevices,
    knowledgeBases,
    mcpServers,
    owners,
    canAct,
    canManage,
    defaultGuardrails,
    onSave,
    onClose,
}: {
    current: AssistantAdminItem | null;
    initialFolderId: number | null;
    roles: RoleOption[];
    providers: ProviderItem[];
    sources: SourceItem[];
    folders: FolderItem[];
    aiDevices: AiDeviceOption[];
    // Bases que quem edita lê.
    knowledgeBases: KnowledgeBaseItem[];
    // Servidores MCP para escolher ferramentas. null: não carregou; as ligações ficam como estão.
    mcpServers: McpServerOption[] | null;
    // null: a lista não carregou; o responsável fica como está.
    owners: UserOption[] | null;
    canAct: boolean;
    canManage: boolean;
    // null: não carregou; as proteções ficam como estão.
    defaultGuardrails: string | null;
    onSave: (payload: AssistantSave, options: EditorSaveOptions) => Promise<void>;
    onClose: () => void;
}) {
    const [name, setName] = useState(current?.name ?? "");
    const [description, setDescription] = useState(current?.description ?? "");
    const [instructions, setInstructions] = useState(current?.instructions ?? "");
    const [providerId, setProviderId] = useState<number | null>(current?.provider_id ?? providers[0]?.id ?? null);
    const [roleIds, setRoleIds] = useState<number[]>(current?.role_ids ?? []);
    const [sourceIds, setSourceIds] = useState<number[]>(current?.source_ids ?? []);
    const [folderId, setFolderId] = useState<number | null>(current ? current.folder_id : initialFolderId);
    const [aiDeviceIds, setAiDeviceIds] = useState<string[]>(current?.ai_device_ids ?? []);
    const [maxToolCalls, setMaxToolCalls] = useState(current?.max_tool_calls != null ? String(current.max_tool_calls) : "");
    const [deadline, setDeadline] = useState(current?.answer_deadline_seconds != null ? String(current.answer_deadline_seconds) : "");
    const initialProvider = providers.find((item) => item.id === (current?.provider_id ?? providers[0]?.id)) ?? null;
    const [modelChoice, setModelChoice] = useState(() => initialModelChoice(current?.model ?? "", initialProvider));
    const [fallbackChoice, setFallbackChoice] = useState(() => initialModelChoice(current?.fallback_model ?? "", initialProvider));
    const [fallbackProviders, setFallbackProviders] = useState<FallbackProvider[]>(current?.fallback_providers ?? []);
    const [strictModel, setStrictModel] = useState(Boolean(current?.strict_model));
    const [historyMax, setHistoryMax] = useState(current?.history_max_chars != null ? String(current.history_max_chars) : "");
    const [toolResultMax, setToolResultMax] = useState(current?.tool_result_max_chars != null ? String(current.tool_result_max_chars) : "");
    const [icon, setIcon] = useState(current?.icon ?? "");
    const initialOwnerId = current ? current.owner_user_id : null;
    const [ownerId, setOwnerId] = useState<number | null>(initialOwnerId);
    const [starterPrompts, setStarterPrompts] = useState<string[]>(current?.starter_prompts ?? []);
    const [memoryMode, setMemoryMode] = useState<MemoryMode>(current?.memory_mode ?? "turns");
    const [memoryTurns, setMemoryTurns] = useState(current?.memory_turns != null ? String(current.memory_turns) : "");
    const [mcpLinks, setMcpLinks] = useState<McpToolLink[]>(current?.mcp_servers ?? []);
    const [knowledgeIds, setKnowledgeIds] = useState<number[]>(current?.knowledge_base_ids ?? []);
    const [chatFilesMode, setChatFilesMode] = useState<ChatFilesMode>(current?.chat_files_mode ?? "request");
    const [chatFilesBaseId, setChatFilesBaseId] = useState<number | null>(current?.chat_files_base_id ?? null);
    const [creativity, setCreativity] = useState(current?.creativity != null ? String(current.creativity).replace(".", ",") : "");
    const [outputFormat, setOutputFormat] = useState<OutputFormat>(current?.output_format ?? "text");
    const [schemaText, setSchemaText] = useState(formatOutputSchema(current?.output_schema));
    const [guardrails, setGuardrails] = useState(current?.guardrails ?? defaultGuardrails ?? "");
    const [filter, setFilter] = useState<ContentFilterDraft>(() => ({
        blocked: termsToText(current?.content_filter.blocked_terms ?? []),
        mask: current?.content_filter.mask ?? [],
        topic: termsToText(current?.content_filter.topic_terms ?? []),
    }));
    const wasActing = Boolean(current?.can_act);
    const [acting, setActing] = useState(wasActing);
    const [actingConfirmation, setActingConfirmation] = useState("");

    // Só pede a confirmação ao ligar; quem já age ou vai desligar não digita nada.
    const turningOn = acting && !wasActing;
    const actingConfirmed = !turningOn || actingConfirmation.trim() === canActWord();
    const maxToolCallsError = optionalNumberError(maxToolCalls, 1);
    const deadlineError = optionalNumberError(deadline, 10);
    const provider = providers.find((item) => item.id === providerId) ?? null;
    const nameError = name.trim() ? "" : t("Informe o nome.");
    const sourcesById = new Map(sources.map((source) => [source.id, source]));
    const selectedSources = sourceIds.map((id) => sourcesById.get(id)).filter((source): source is SourceItem => Boolean(source));
    const responderSource = selectedSources.find(sourceAnswersAlone) ?? null;
    const options = folderOptions(folders);
    const aiDevicesById = new Map(aiDevices.map((device) => [device.agent_id, device]));
    // Marcadas que saíram da lista (excluídas ou sem Função IA): aparecem para desmarcar.
    const missingAiDeviceIds = aiDeviceIds.filter((id) => !aiDevicesById.has(id));
    const aiDeviceItems = [
        ...aiDevices.map((device) => ({ id: device.agent_id, name: device.name })),
        ...missingAiDeviceIds.map((id) => ({ id, name: id })),
    ];
    const allAiDevicesMarked = aiDevices.every((device) => aiDeviceIds.includes(device.agent_id));

    const sessionProvider = isSessionProvider(provider);
    const creativityParsed = parseCreativity(creativity);
    const schemaParsed = outputFormat === "json" ? parseOutputSchema(schemaText) : { value: null, error: "" };
    const jsonBlocked = outputFormat === "json" && sessionProvider && !responderSource;
    const modelOtherError = modelChoice.select === OTHER_MODEL && !modelChoice.other.trim() ? t("Digite o nome do modelo, ou escolha outra opção.") : "";
    const effectiveModel = modelChoice.select === ""
        ? null
        : modelChoice.select === OTHER_MODEL ? modelChoice.other.trim() || null : modelChoice.select;
    const guardrailsEditable = canManage && defaultGuardrails !== null;
    const guardrailsIsDefault = defaultGuardrails !== null && guardrailsPayload(guardrails, defaultGuardrails) === null;
    const guardrailsError = guardrails.trim().length > GUARDRAILS_MAX_CHARS ? t("Use no máximo {GUARDRAILS_MAX_CHARS} caracteres.", { GUARDRAILS_MAX_CHARS }) : "";
    const fallbackOtherError = fallbackChoice.select === OTHER_MODEL && !fallbackChoice.other.trim() ? t("Digite o nome do modelo reserva, ou escolha outra opção.") : "";
    const effectiveFallback = fallbackChoice.select === ""
        ? null
        : fallbackChoice.select === OTHER_MODEL ? fallbackChoice.other.trim() || null : fallbackChoice.select;
    // Em sessão, a conversa fica no provedor principal: não há reserva.
    const effectiveFallbackProviders = responderSource || sessionProvider ? [] : fallbackProviders;
    const fallbackListError = fallbackProvidersError(effectiveFallbackProviders, providers, providerId);
    const promptsError = starterPromptsError(starterPrompts);
    const memoryTurnsError = memoryMode === "none" ? "" : optionalNumberError(memoryTurns, 1, MEMORY_TURNS_MAX);
    const historyMaxError = responderSource || memoryMode === "none" ? "" : optionalNumberError(historyMax, HISTORY_MIN_CHARS, HISTORY_MAX_CHARS);
    const toolResultMaxError = responderSource ? "" : optionalNumberError(toolResultMax, TOOL_RESULT_MIN_CHARS, TOOL_RESULT_MAX_CHARS);
    const basesById = new Map(knowledgeBases.map((base) => [base.id, base]));
    // Ligadas que você não lê (ou que foram apagadas): aparecem para desmarcar.
    const hiddenKnowledgeIds = knowledgeIds.filter((id) => !basesById.has(id));
    const knowledgeItems = [
        ...knowledgeBases.map((base) => ({ id: base.id, name: base.name })),
        ...hiddenKnowledgeIds.map((id) => ({ id, name: t("Base nº {id}", { id }) })),
    ];
    // Base que recebe arquivos: precisa poder contribuir; a já escolhida fica na lista.
    const fileBases = knowledgeBases.filter(
        (base) => base.my_level === "contribuir" || base.my_level === "promover" || base.id === current?.chat_files_base_id,
    );
    const chatFilesBaseMissing = chatFilesBaseId !== null && !fileBases.some((base) => base.id === chatFilesBaseId);
    const chatFilesError = chatFilesMode === "base" && chatFilesBaseId === null ? t("Escolha a base que recebe os arquivos.") : "";
    const mcpKnown = new Set((mcpServers ?? []).map((server) => server.id));
    const mcpMissing = mcpServers !== null && mcpLinks.some((link) => !mcpKnown.has(link.server_id));
    const ownerKnown = ownerId === null || (owners ?? []).some((owner) => owner.id === ownerId);

    const blocked = Boolean(nameError) || Boolean(maxToolCallsError) || Boolean(deadlineError) || !actingConfirmed
        || (!responderSource && (Boolean(creativityParsed.error) || Boolean(schemaParsed.error) || jsonBlocked
            || Boolean(modelOtherError) || (!strictModel && (Boolean(fallbackOtherError) || Boolean(fallbackListError))) || Boolean(memoryTurnsError) || Boolean(toolResultMaxError) || Boolean(historyMaxError)))
        || (guardrailsEditable && Boolean(guardrailsError))
        || (canManage && Boolean(contentFilterDraftError(filter, true)))
        || Boolean(promptsError) || Boolean(chatFilesError) || (!responderSource && mcpMissing);

    const changeProvider = (nextId: number | null) => {
        setProviderId(nextId);
        const next = providers.find((item) => item.id === nextId) ?? null;
        // Modelo escolhido que o provedor novo não lista vira "Outro", sem perder o nome.
        if (modelChoice.select && modelChoice.select !== OTHER_MODEL && !next?.model_options.includes(modelChoice.select)) {
            setModelChoice({ select: OTHER_MODEL, other: modelChoice.select });
        }
    };

    const goTo = (key: SectionKey) => {
        const heading = document.getElementById(`${sectionId(key)}-title`);
        if (!heading) return;
        const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        heading.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
        heading.focus({ preventScroll: true });
    };

    const payload = (): AssistantSave => {
        const base: AssistantSave = {
            name: name.trim(),
            description: description.trim() || null,
            instructions: instructions.trim(),
            provider_id: responderSource ? null : providerId,
            folder_id: folderId,
            role_ids: roleIds,
            source_ids: sourceIds,
            max_tool_calls: optionalNumber(maxToolCalls),
            answer_deadline_seconds: optionalNumber(deadline),
            can_act: acting,
            confirmation: turningOn ? CAN_ACT_CONFIRMATION : null,
            ai_device_ids: aiDeviceIds,
            // Fonte que responde sozinha não usa modelo nem formato do Lion.
            model: responderSource ? null : effectiveModel,
            creativity: responderSource ? null : creativityParsed.value,
            output_format: responderSource ? "text" : outputFormat,
            output_schema: responderSource || outputFormat !== "json" ? null : schemaParsed.value,
            icon: icon || null,
            starter_prompts: starterPromptsPayload(starterPrompts),
            memory_mode: memoryMode,
            memory_turns: memoryMode === "none" ? null : optionalNumber(memoryTurns),
            fallback_model: responderSource ? null : effectiveFallback,
            strict_model: strictModel,
            history_max_chars: responderSource || memoryMode === "none" ? null : optionalNumber(historyMax),
            tool_result_max_chars: responderSource ? null : optionalNumber(toolResultMax),
            fallback_providers: effectiveFallbackProviders.map((item) => ({ ...item, model: item.model?.trim() || null })),
            knowledge_base_ids: knowledgeIds,
            chat_files_mode: chatFilesMode,
            chat_files_base_id: chatFilesMode === "base" ? chatFilesBaseId : null,
        };
        // Fonte que responde sozinha não chama ferramentas do Lion. Lista que não carregou: o servidor mantém.
        if (responderSource) base.mcp_servers = [];
        else if (mcpServers !== null) base.mcp_servers = mcpLinks;
        if (owners !== null && ownerId !== initialOwnerId) base.owner_user_id = ownerId;
        // Quem não gerencia não manda as proteções: o servidor mantém as salvas.
        if (guardrailsEditable && defaultGuardrails !== null) base.guardrails = guardrailsPayload(guardrails, defaultGuardrails);
        // Mesmo caso do filtro: só quem gerencia manda.
        if (canManage) {
            base.content_filter = {
                blocked_terms: termsFromText(filter.blocked),
                mask: filter.mask,
                topic_terms: termsFromText(filter.topic),
            };
        }
        return base;
    };

    return (
        <AssistantFormDialog
            idPrefix="assistant-editor"
            eyebrow={current ? t("Editar agente") : t("Novo agente")}
            title={current ? current.name : t("Criar agente")}
            description={t("Preencha as 7 seções. Salvar muda só o rascunho; para quem conversa usar, publique no catálogo.")}
            submitLabel={current ? t("Salvar agente") : t("Criar agente")}
            errorTitle={t("Agente não salvo")}
            submitDisabled={blocked}
            wide
            onClose={onClose}
            onSubmit={() => onSave(payload(), { thenTest: false })}
            secondarySubmit={{ label: t("Salvar e testar"), onSubmit: () => onSave(payload(), { thenTest: true }) }}
        >
            <nav className="assistant-editor__nav" aria-label={t("Seções do agente")}>
                {SECTIONS.map((section, index) => (
                    <Button key={section.key} variant="ghost" size="sm" onClick={() => goTo(section.key)}>
                        {`${index + 1}. ${section.title}`}
                    </Button>
                ))}
            </nav>
            <div className="assistant-editor__sections">
                <EditorSection sectionKey="identity" number={1} hint={t("Como o agente aparece, onde fica e quem pode usar.")}>
                    <TextField
                        id="assistant-editor-name"
                        label={t("Nome")}
                        maxLength={80}
                        required
                        value={name}
                        error={name ? nameError : ""}
                        onChange={(event) => setName(event.target.value)}
                    />
                    <TextField
                        id="assistant-editor-description"
                        label={t("Descrição")}
                        description={t("Aparece para quem conversa com o agente.")}
                        maxLength={500}
                        value={description}
                        onChange={(event) => setDescription(event.target.value)}
                    />
                    <fieldset className="agent-icon-picker">
                        <legend>{t("Ícone")}</legend>
                        <p className="mcp-role-picker__hint">{t("Aparece no catálogo e no chat.")}</p>
                        <div className="agent-icon-picker__grid">
                            {AGENT_ICONS.map(({ name: iconName, label, Icon }) => (
                                <label key={iconName} className="agent-icon-picker__option" title={label}>
                                    <input
                                        type="radio"
                                        name="assistant-editor-icon"
                                        value={iconName}
                                        checked={(icon || "bot") === iconName}
                                        onChange={() => setIcon(iconName === "bot" ? "" : iconName)}
                                    />
                                    <span className="agent-icon-picker__tile">
                                        <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
                                        <span className="sr-only">{label}</span>
                                    </span>
                                </label>
                            ))}
                        </div>
                    </fieldset>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-editor-owner">{t("Responsável")}</label>
                        {owners === null ? (
                            <p className="ui-field__description" id="assistant-editor-owner">
                                {t("{owner_name}. A lista de usuários não carregou; o responsável fica como está.", { owner_name: current?.owner_name ?? "Sem responsável" })}
                            </p>
                        ) : (
                            <>
                                <PremiumSelect
                                    id="assistant-editor-owner"
                                    aria-label={t("Responsável")}
                                    aria-describedby="assistant-editor-owner-hint"
                                    value={ownerId === null ? "" : String(ownerId)}
                                    onChange={(event) => setOwnerId(event.target.value ? Number(event.target.value) : null)}
                                >
                                    <option value="">{current ? t("Sem responsável") : t("Eu (quem cria)")}</option>
                                    {!ownerKnown && ownerId !== null && (
                                        <option value={ownerId}>{t("{name} (inativo)", { name: current?.owner_name ?? t("Usuário nº {ownerId}", { ownerId }) })}</option>
                                    )}
                                    {owners.map((owner) => (
                                        <option key={owner.id} value={owner.id}>{owner.name}</option>
                                    ))}
                                </PremiumSelect>
                                <p className="ui-field__description" id="assistant-editor-owner-hint">
                                    {t("Quem responde pelo agente. Aparece no catálogo e na auditoria.")}
                                </p>
                            </>
                        )}
                    </div>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-editor-folder">{t("Pasta")}</label>
                        <PremiumSelect
                            id="assistant-editor-folder"
                            aria-label={t("Pasta")}
                            aria-describedby="assistant-editor-folder-path"
                            value={folderId === null ? "" : String(folderId)}
                            onChange={(event) => setFolderId(event.target.value ? Number(event.target.value) : null)}
                        >
                            <option value="">{t("Sem pasta")}</option>
                            {options.map((option) => (
                                <option key={option.id} value={option.id}>
                                    {`${"— ".repeat(Math.min(option.depth, 4))}${option.name}`}
                                </option>
                            ))}
                        </PremiumSelect>
                        <p className="ui-field__description" id="assistant-editor-folder-path">
                            {t("Fica em: {formatFolderPath}", { formatFolderPath: formatFolderPath(folderPath(folders, folderId)) })}
                        </p>
                    </div>
                    <CheckList
                        legend={t("Perfis que podem usar")}
                        hint={t("A pessoa também precisa da permissão Assistants:use.")}
                        empty={t("Nenhum perfil de acesso cadastrado.")}
                        items={roles}
                        selected={roleIds}
                        onChange={setRoleIds}
                    />
                    {roleIds.length === 0 && (
                        <p className="mcp-role-picker__warning" role="status">{t("Sem perfis, ninguém consegue usar este agente.")}</p>
                    )}
                </EditorSection>

                <EditorSection sectionKey="instructions" number={2}>
                    {responderSource ? (
                        <p className="assistant-step__hint">
                            {t("Numa fonte do tipo \"{responder}\", o jeito de responder fica no código da fonte. Para mudar, a TI publica uma versão nova do ZIP.", { responder: SOURCE_MODE_LABELS.responder })}
                        </p>
                    ) : (
                        <TextAreaField
                            id="assistant-editor-instructions"
                            label={t("Instruções")}
                            description={t("Regras deste agente. Ex.: Responda só com o que estiver nos documentos. Se não encontrar, diga que não encontrou e indique o contato do RH. Sem uma regra assim, a IA pode completar com conhecimento geral, avisando que não é regra da empresa.")}
                            rows={6}
                            maxLength={8000}
                            value={instructions}
                            onChange={(event) => setInstructions(event.target.value)}
                        />
                    )}
                    <fieldset className="mcp-role-picker agent-prompts">
                        <legend>{t("Perguntas prontas")}</legend>
                        <p className="mcp-role-picker__hint">
                            {t("Botões que aparecem no começo da conversa. Até {STARTER_PROMPTS_MAX}, com até {STARTER_PROMPT_MAX_CHARS} caracteres cada.", { STARTER_PROMPTS_MAX, STARTER_PROMPT_MAX_CHARS })}
                        </p>
                        {starterPrompts.length === 0 && <p className="assistant-step__hint">{t("Nenhuma pergunta pronta.")}</p>}
                        {starterPrompts.map((prompt, index) => (
                            <div key={index} className="agent-prompts__row">
                                <TextField
                                    id={`assistant-editor-prompt-${index}`}
                                    label={t("Pergunta {index}", { index: index + 1 })}
                                    maxLength={STARTER_PROMPT_MAX_CHARS + 20}
                                    value={prompt}
                                    error={prompt.trim().length > STARTER_PROMPT_MAX_CHARS ? t("Use até {STARTER_PROMPT_MAX_CHARS} caracteres.", { STARTER_PROMPT_MAX_CHARS }) : ""}
                                    onChange={(event) => setStarterPrompts(starterPrompts.map((item, i) => (i === index ? event.target.value : item)))}
                                />
                                <Button
                                    variant="ghost"
                                    size="sm"
                                    aria-label={t("Remover pergunta {index}", { index: index + 1 })}
                                    onClick={() => setStarterPrompts(starterPrompts.filter((_, i) => i !== index))}
                                >
                                    {t("Remover")}
                                </Button>
                            </div>
                        ))}
                        <div>
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={starterPrompts.length >= STARTER_PROMPTS_MAX}
                                onClick={() => setStarterPrompts([...starterPrompts, ""])}
                            >
                                {t("Adicionar pergunta")}
                            </Button>
                        </div>
                        {promptsError && <p className="mcp-role-picker__warning" role="status">{promptsError}</p>}
                    </fieldset>
                </EditorSection>

                <EditorSection sectionKey="model" number={3} hint={t("Quem escreve a resposta, com qual modelo e em qual formato.")}>
                    {responderSource ? (
                        <>
                            <div className="assistant-mode" role="status" aria-live="polite">
                                <strong>{t("A fonte \"{name}\" responde sozinha", { name: responderSource.name })}</strong>
                                <p>{t("O código dela escreve a resposta com a IA dele. Provedor, modelo e formato do Lion não são usados.")}</p>
                                <p>
                                    {responderSource.vault_credential_name
                                        ? t("A chave que o código usa fica no Cofre, na credencial \"{vault_credential_name}\".", { vault_credential_name: responderSource.vault_credential_name })
                                        : t("A fonte não tem credencial do Cofre. Se o código precisa de chave, ligue uma em Fontes de conhecimento > Editar.")}
                                </p>
                            </div>
                            <FeedbackBanner tone="warning" title={t("Dados enviados pelo código da fonte")} message={dataWarning()} />
                        </>
                    ) : (
                        <>
                            <div className="ui-field">
                                <label className="ui-field__label" htmlFor="assistant-editor-provider">{t("Provedor de IA")}</label>
                                <PremiumSelect
                                    id="assistant-editor-provider"
                                    aria-label={t("Provedor de IA")}
                                    value={providerId === null ? "" : String(providerId)}
                                    onChange={(event) => changeProvider(event.target.value ? Number(event.target.value) : null)}
                                >
                                    <option value="">{t("Nenhum (não pode ser publicado)")}</option>
                                    {providers.map((item) => (
                                        <option key={item.id} value={item.id}>{`${item.name} · ${item.model}`}</option>
                                    ))}
                                </PremiumSelect>
                            </div>
                            {provider?.runs_in_cloud && (
                                <FeedbackBanner
                                    tone="warning"
                                    title={t("Este provedor roda na nuvem")}
                                    message={t("Trechos dos arquivos das fontes e as perguntas serão enviados a {name} para gerar as respostas.", { name: provider.name })}
                                />
                            )}
                            <div className="assistant-limits">
                                <div className="ui-field">
                                    <label className="ui-field__label" htmlFor="assistant-editor-model">{t("Modelo")}</label>
                                    <PremiumSelect
                                        id="assistant-editor-model"
                                        aria-label={t("Modelo")}
                                        aria-describedby="assistant-editor-model-hint"
                                        value={modelChoice.select}
                                        onChange={(event) => setModelChoice({ select: event.target.value, other: modelChoice.other })}
                                    >
                                        <option value="">{provider ? t("Do provedor ({model})", { model: provider.model }) : t("Do provedor")}</option>
                                        {(provider?.model_options ?? []).map((option) => (
                                            <option key={option} value={option}>{option}</option>
                                        ))}
                                        <option value={OTHER_MODEL}>{t("Outro (digitar)")}</option>
                                    </PremiumSelect>
                                    <p className="ui-field__description" id="assistant-editor-model-hint">
                                        {provider && provider.model_options.length === 0
                                            ? t("Este provedor não tem lista de modelos. Quem configura provedores pode montar a lista na página Provedores de IA.")
                                            : t("A lista vem do cadastro do provedor.")}
                                    </p>
                                </div>
                                <TextField
                                    id="assistant-editor-creativity"
                                    label={t("Criatividade (opcional)")}
                                    description={t("De {CREATIVITY_MIN} a {CREATIVITY_MAX}. Menor: respostas mais previsíveis. Vazio: o provedor decide.", { CREATIVITY_MIN, CREATIVITY_MAX })}
                                    inputMode="decimal"
                                    maxLength={4}
                                    value={creativity}
                                    error={creativityParsed.error}
                                    onChange={(event) => setCreativity(event.target.value)}
                                />
                            </div>
                            {modelChoice.select === OTHER_MODEL && (
                                <TextField
                                    id="assistant-editor-model-other"
                                    label={t("Nome do modelo")}
                                    description={t("Exatamente como o provedor chama. Ex.: claude-opus-5-5, gpt-5, llama3.1")}
                                    maxLength={200}
                                    spellCheck={false}
                                    autoComplete="off"
                                    value={modelChoice.other}
                                    error={modelOtherError}
                                    onChange={(event) => setModelChoice({ select: OTHER_MODEL, other: event.target.value })}
                                />
                            )}
                            {creativity.trim() && provider && !usesCreativity(provider) && (
                                <p className="mcp-role-picker__warning" role="status">
                                    {t("O molde do provedor \"{name}\" não usa {{criatividade}}: o valor fica salvo, mas não muda a resposta.", { name: provider.name })}
                                </p>
                            )}
                            <Switch
                                label={t("Fixo estrito")}
                                description={t("Ligado: só responde com o modelo escolhido. Sem modelo reserva, sem provedores reserva e sem troca feita pelo provedor; resposta de outro modelo é recusada.")}
                                checked={strictModel}
                                onChange={(event) => setStrictModel(event.target.checked)}
                            />
                            {strictModel ? (
                                <p className="assistant-step__hint" role="status">
                                    {t("Com Fixo estrito ligado, as reservas ficam guardadas, mas não são usadas.")}
                                </p>
                            ) : (<>
                            <div className="ui-field">
                                <label className="ui-field__label" htmlFor="assistant-editor-fallback">{t("Modelo reserva (opcional)")}</label>
                                <PremiumSelect
                                    id="assistant-editor-fallback"
                                    aria-label={t("Modelo reserva")}
                                    aria-describedby="assistant-editor-fallback-hint"
                                    value={fallbackChoice.select}
                                    onChange={(event) => setFallbackChoice({ select: event.target.value, other: fallbackChoice.other })}
                                >
                                    <option value="">{t("Sem reserva")}</option>
                                    {(provider?.model_options ?? []).map((option) => (
                                        <option key={option} value={option}>{option}</option>
                                    ))}
                                    <option value={OTHER_MODEL}>{t("Outro (digitar)")}</option>
                                </PremiumSelect>
                                <p className="ui-field__description" id="assistant-editor-fallback-hint">
                                    {t("Se o modelo principal estourar o tempo, bater no limite do provedor ou ficar fora do ar, o Lion tenta 1 vez com este, no tempo que sobrar. Chave errada ou resposta inválida não trocam de modelo.")}
                                </p>
                            </div>
                            {fallbackChoice.select === OTHER_MODEL && (
                                <TextField
                                    id="assistant-editor-fallback-other"
                                    label={t("Nome do modelo reserva")}
                                    maxLength={200}
                                    spellCheck={false}
                                    autoComplete="off"
                                    value={fallbackChoice.other}
                                    error={fallbackOtherError}
                                    onChange={(event) => setFallbackChoice({ select: OTHER_MODEL, other: event.target.value })}
                                />
                            )}
                            {sessionProvider ? (
                                <p className="assistant-step__hint">
                                    {t("Este provedor trabalha em sessão: a conversa fica nele, então não há provedores reserva.")}
                                </p>
                            ) : (
                                <AssistantFallbackProviders
                                    value={fallbackProviders}
                                    providers={providers}
                                    mainProviderId={providerId}
                                    onChange={setFallbackProviders}
                                />
                            )}
                            </>)}
                            <fieldset className="assistant-editor__choice">
                                <legend>{t("Formato da resposta")}</legend>
                                <label className="mcp-role-option">
                                    <input
                                        type="radio"
                                        name="assistant-editor-output"
                                        checked={outputFormat === "text"}
                                        onChange={() => setOutputFormat("text")}
                                    />
                                    <span>{t("Texto livre")}</span>
                                </label>
                                <label className="mcp-role-option">
                                    <input
                                        type="radio"
                                        name="assistant-editor-output"
                                        checked={outputFormat === "json"}
                                        disabled={sessionProvider && outputFormat !== "json"}
                                        onChange={() => setOutputFormat("json")}
                                    />
                                    <span>
                                        {t("JSON")}
                                        <small className="assistant-option-note">
                                            {sessionProvider
                                                ? t("Indisponível: este provedor trabalha em sessão e não devolve JSON conferido.")
                                                : t("O Lion confere a resposta e, se vier errada, pede 1 conserto à IA.")}
                                        </small>
                                    </span>
                                </label>
                            </fieldset>
                            {jsonBlocked && (
                                <p className="mcp-role-picker__warning" role="status">
                                    {t("Este provedor trabalha em sessão e não devolve JSON conferido. Use texto livre ou escolha outro provedor.")}
                                </p>
                            )}
                            {outputFormat === "json" && (
                                <TextAreaField
                                    id="assistant-editor-schema"
                                    label={t("Esquema da resposta (opcional)")}
                                    description={t("JSON Schema com \"type\": \"object\". Vazio: aceita qualquer objeto JSON. Até 16 KB.")}
                                    className="assistant-code-input"
                                    rows={6}
                                    spellCheck={false}
                                    value={schemaText}
                                    error={schemaParsed.error}
                                    onChange={(event) => setSchemaText(event.target.value)}
                                />
                            )}
                        </>
                    )}
                    <fieldset className="assistant-editor__choice">
                        <legend>{t("Memória da conversa")}</legend>
                        {([
                            ["none", t("Sem memória"), t("Cada pergunta vai sozinha. A IA não vê as mensagens anteriores.")],
                            ["turns", t("Últimas mensagens"), t("A IA vê as últimas perguntas e respostas da conversa.")],
                            ["summary", t("Resumo"), t("A IA vê as últimas mensagens e um resumo do que veio antes. Fazer o resumo gasta uma chamada à IA.")],
                        ] as const).map(([value, label, note]) => (
                            <label key={value} className="mcp-role-option">
                                <input
                                    type="radio"
                                    name="assistant-editor-memory"
                                    checked={memoryMode === value}
                                    onChange={() => setMemoryMode(value)}
                                />
                                <span>
                                    {label}
                                    <small className="assistant-option-note">{note}</small>
                                </span>
                            </label>
                        ))}
                    </fieldset>
                    {memoryMode !== "none" && !responderSource && (
                        <TextField
                            id="assistant-editor-history-max"
                            label={t("Tamanho do histórico, em caracteres (opcional)")}
                            description={t("De {min} a {max}. As mensagens mais antigas saem primeiro; no modo Resumo, entram no resumo. Vazio: vale só a quantidade. Não vale para provedor que trabalha em sessão.", { min: HISTORY_MIN_CHARS, max: HISTORY_MAX_CHARS })}
                            inputMode="numeric"
                            maxLength={7}
                            value={historyMax}
                            error={historyMaxError}
                            onChange={(event) => setHistoryMax(event.target.value)}
                        />
                    )}
                    {memoryMode !== "none" && (
                        <TextField
                            id="assistant-editor-memory-turns"
                            label={t("Perguntas e respostas lembradas (opcional)")}
                            description={t("Pares de pergunta e resposta, de 1 a {MEMORY_TURNS_MAX}. Vazio: {MEMORY_TURNS_DEFAULT}.", { MEMORY_TURNS_MAX, MEMORY_TURNS_DEFAULT })}
                            inputMode="numeric"
                            maxLength={2}
                            value={memoryTurns}
                            error={memoryTurnsError}
                            onChange={(event) => setMemoryTurns(event.target.value)}
                        />
                    )}
                </EditorSection>

                <EditorSection sectionKey="knowledge" number={4} hint={t("Bases de documentos que o Lion busca e fontes (código Python) que o agente consulta.")}>
                    <CheckList
                        legend={t("Bases de conhecimento")}
                        hint={t("O Lion busca os trechos das bases marcadas e manda junto com a pergunta. A resposta cita o documento e a página.")}
                        empty={t("Nenhuma base que você possa ler. Crie uma na página Conhecimento.")}
                        items={knowledgeItems}
                        selected={knowledgeIds}
                        onChange={setKnowledgeIds}
                        noteFor={(item) => {
                            const base = basesById.get(item.id);
                            if (!base) return t("Você não lê esta base, ou ela foi apagada. Continua ligada até alguém desmarcar.");
                            const ready = base.documents.pronta ?? 0;
                            return `${ready} ${ready === 1 ? t("documento pronto") : t("documentos prontos")}.`;
                        }}
                    />
                    <fieldset className="assistant-editor__choice">
                        <legend>{t("Arquivos anexados no chat")}</legend>
                        <label className="mcp-role-option">
                            <input
                                type="radio"
                                name="assistant-editor-chat-files"
                                checked={chatFilesMode === "request"}
                                onChange={() => setChatFilesMode("request")}
                            />
                            <span>
                                {t("Só no pedido")}
                                <small className="assistant-option-note">{t("O arquivo vale só para a conversa de quem anexou e vence no prazo das Configurações.")}</small>
                            </span>
                        </label>
                        <label className="mcp-role-option">
                            <input
                                type="radio"
                                name="assistant-editor-chat-files"
                                checked={chatFilesMode === "base"}
                                disabled={fileBases.length === 0 && chatFilesMode !== "base"}
                                onChange={() => setChatFilesMode("base")}
                            />
                            <span>
                                {t("Guardar numa base")}
                                <small className="assistant-option-note">
                                    {fileBases.length === 0
                                        ? t("Indisponível: você não pode contribuir em nenhuma base.")
                                        : t("Todo arquivo anexado também entra na base escolhida e fica visível para quem lê a base.")}
                                </small>
                            </span>
                        </label>
                    </fieldset>
                    {chatFilesMode === "base" && (
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor="assistant-editor-chat-files-base">{t("Base que recebe os arquivos")}</label>
                            <PremiumSelect
                                id="assistant-editor-chat-files-base"
                                aria-label={t("Base que recebe os arquivos")}
                                value={chatFilesBaseId === null ? "" : String(chatFilesBaseId)}
                                onChange={(event) => setChatFilesBaseId(event.target.value ? Number(event.target.value) : null)}
                            >
                                <option value="">{t("Escolha uma base")}</option>
                                {chatFilesBaseMissing && <option value={chatFilesBaseId}>{t("Base nº {chatFilesBaseId}", { chatFilesBaseId })}</option>}
                                {fileBases.map((base) => (
                                    <option key={base.id} value={base.id}>{base.name}</option>
                                ))}
                            </PremiumSelect>
                            {chatFilesError && <p className="ui-field__error" role="alert">{chatFilesError}</p>}
                        </div>
                    )}
                    {chatFilesMode === "base" && (
                        <FeedbackBanner
                            tone="warning"
                            title={t("Arquivos do chat ficam na base")}
                            message={t("Quem conversa vê este aviso antes de anexar. O arquivo deixa de ser privado de quem anexou.")}
                        />
                    )}
                    <CheckList
                        legend={t("Fontes de conhecimento")}
                        hint={t("Uma fonte do tipo \"{responder}\" precisa ficar sozinha no agente.", { responder: SOURCE_MODE_LABELS.responder })}
                        empty={t("Nenhuma fonte cadastrada. Quem administra cadastra em Ferramentas, na área Fontes Python.")}
                        items={sources}
                        selected={sourceIds}
                        onChange={setSourceIds}
                        isDisabled={(source) => (responderSource ? true : sourceIds.length > 0 && sourceAnswersAlone(source))}
                        noteFor={(source) => {
                            if (!source.current_version) return t("Sem versão: envie o ZIP antes de publicar o agente.");
                            if (sourceAnswersAlone(source)) return t("{responder}: o código escreve a resposta com a IA dele.", { responder: SOURCE_MODE_LABELS.responder });
                            return `${SOURCE_MODE_LABELS.tools}.`;
                        }}
                    />
                </EditorSection>

                <EditorSection sectionKey="tools" number={5} hint={t("Funções que a IA pode chamar e se o agente pode mudar algo nos sistemas.")}>
                    {responderSource ? (
                        <p className="assistant-step__hint">{t("A fonte que responde sozinha não expõe funções para a IA do Lion.")}</p>
                    ) : selectedSources.length === 0 ? (
                        <p className="assistant-step__hint">{t("Nenhuma fonte marcada em Conhecimento: sem funções de fontes.")}</p>
                    ) : (
                        <ul className="assistant-editor__tools">
                            {selectedSources.map((source) => (
                                <li key={source.id}>
                                    <strong>{source.name}</strong>
                                    <span>
                                        {source.current_version?.tools.length
                                            ? source.current_version.tools.map((tool) => tool.name).join(", ")
                                            : t("Sem funções na versão atual.")}
                                    </span>
                                </li>
                            ))}
                        </ul>
                    )}
                    {!responderSource && mcpServers === null && (
                        <p className="mcp-role-picker__warning" role="status">
                            {t("Não foi possível carregar os servidores MCP. As ferramentas MCP deste agente ficam como estão.")}
                        </p>
                    )}
                    {!responderSource && mcpServers !== null && (
                        <McpToolPicker servers={mcpServers} links={mcpLinks} canAct={acting} onChange={setMcpLinks} />
                    )}
                    <Switch
                        label={t("Pode agir")}
                        description={canAct || wasActing
                            ? t("Desligado: o agente só consulta e responde. Ligado: ele pode pedir para agir, e cada ação espera Aprovar ou Negar de quem conversa.")
                            : t("Para ligar, é preciso a permissão Agir dos Agentes. Peça a quem administra o Lion.")}
                        checked={acting}
                        disabled={!acting && !canAct}
                        onChange={(event) => {
                            setActing(event.target.checked);
                            setActingConfirmation("");
                        }}
                    />
                    {turningOn && (
                        <>
                            <FeedbackBanner
                                tone="warning"
                                title={t("O agente poderá mudar coisas nos sistemas")}
                                message={t("Cada ação aparece no chat e só acontece depois de Aprovar. Sem resposta no prazo, a ação é negada. A mudança fica na auditoria.")}
                            />
                            <TextField
                                id="assistant-editor-can-act-confirmation"
                                label={t("Digite {word} para confirmar", { word: canActWord() })}
                                autoComplete="off"
                                spellCheck={false}
                                maxLength={40}
                                required
                                value={actingConfirmation}
                                onChange={(event) => setActingConfirmation(event.target.value)}
                            />
                        </>
                    )}
                    {!acting && !responderSource && provider?.acts && (
                        <p className="mcp-role-picker__warning" role="status">
                            {t("O provedor \"{name}\" age. Ligue Pode agir ou escolha outro provedor; sem isso, o Lion não salva.", { name: provider.name })}
                        </p>
                    )}
                </EditorSection>

                <EditorSection
                    sectionKey="devices"
                    number={6}
                    hint={t("O chat e as fontes deste agente rodam só nas máquinas marcadas. Máquina nova não entra sozinha: marque aqui.")}
                >
                    <CheckList
                        legend={t("Máquinas de IA")}
                        hint={t("Só aparecem Devices com Função IA ou RPA e IA. Com mais de uma marcada, o Lion usa a menos ocupada.")}
                        empty={t("Nenhum Device com Função IA ou RPA e IA. Quem administra muda a Função em Devices.")}
                        items={aiDeviceItems}
                        selected={aiDeviceIds}
                        onChange={setAiDeviceIds}
                        noteFor={(item) => {
                            const device = aiDevicesById.get(item.id);
                            if (!device) return t("Não é mais máquina de IA ou foi excluída. Desmarque para salvar.");
                            const role = AI_ROLE_LABELS[device.workload_role];
                            return device.available ? t("{role} · disponível agora.", { role }) : t("{role} · fora do ar agora: não atende até voltar.", { role });
                        }}
                    />
                    {aiDevices.length > 0 && (
                        <div>
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={allAiDevicesMarked}
                                onClick={() => setAiDeviceIds([...missingAiDeviceIds.filter((id) => aiDeviceIds.includes(id)), ...aiDevices.map((device) => device.agent_id)])}
                            >
                                {t("Marcar todas")}
                            </Button>
                        </div>
                    )}
                    {aiDeviceIds.length === 0 && (
                        <p className="mcp-role-picker__warning" role="status">{t("Sem máquina marcada, o agente não pode ser testado nem publicado.")}</p>
                    )}
                </EditorSection>

                <EditorSection sectionKey="protections" number={7} hint={t("Limites de cada pergunta e as regras fixas que a IA sempre segue.")}>
                    {!responderSource && (
                        <div className="assistant-limits">
                            <TextField
                                id="assistant-editor-max-tool-calls"
                                label={t("Consultas às fontes por pergunta (opcional)")}
                                description={current ? t("Vazio: usa o valor da página Configurações. Hoje vale {effective_max_tool_calls}.", { effective_max_tool_calls: current.effective_max_tool_calls }) : t("Vazio: usa o valor da página Configurações.")}
                                inputMode="numeric"
                                maxLength={4}
                                value={maxToolCalls}
                                error={maxToolCallsError}
                                onChange={(event) => setMaxToolCalls(event.target.value)}
                            />
                            <TextField
                                id="assistant-editor-deadline"
                                label={t("Tempo total da pergunta, em segundos (opcional)")}
                                description={current ? t("Vazio: usa o valor da página Configurações. Hoje vale {effective_answer_deadline_seconds} s.", { effective_answer_deadline_seconds: current.effective_answer_deadline_seconds }) : t("Vazio: usa o valor da página Configurações.")}
                                inputMode="numeric"
                                maxLength={5}
                                value={deadline}
                                error={deadlineError}
                                onChange={(event) => setDeadline(event.target.value)}
                            />
                            <TextField
                                id="assistant-editor-tool-result-max"
                                label={t("Tamanho de cada resultado de ferramenta, em caracteres (opcional)")}
                                description={t("De {min} a {max}. O que passar é cortado, e a IA é avisada do corte. Vazio: não corta.", { min: TOOL_RESULT_MIN_CHARS, max: TOOL_RESULT_MAX_CHARS })}
                                inputMode="numeric"
                                maxLength={7}
                                value={toolResultMax}
                                error={toolResultMaxError}
                                onChange={(event) => setToolResultMax(event.target.value)}
                            />
                        </div>
                    )}
                    {responderSource ? (
                        <p className="assistant-step__hint">{t("A fonte que responde sozinha segue as regras do código dela.")}</p>
                    ) : defaultGuardrails === null ? (
                        <p className="assistant-step__hint">{t("Não foi possível carregar as proteções padrão. As proteções deste agente ficam como estão.")}</p>
                    ) : (
                        <>
                            <TextAreaField
                                id="assistant-editor-guardrails"
                                label={t("Proteções")}
                                description={canManage
                                    ? t("Regras fixas enviadas à IA em toda pergunta. {limite} vira o número de consultas às fontes. Vazio ou igual ao padrão: usa o padrão.")
                                    : t("Regras fixas enviadas à IA em toda pergunta. Só quem gerencia os Agentes muda.")}
                                className="assistant-code-input"
                                rows={8}
                                maxLength={GUARDRAILS_MAX_CHARS}
                                readOnly={!canManage}
                                value={guardrails}
                                error={guardrailsError}
                                onChange={(event) => setGuardrails(event.target.value)}
                            />
                            <div className="assistant-editor__row">
                                <span className={`mcp-status mcp-status--${guardrailsIsDefault ? "active" : "warning"}`}>
                                    {guardrailsIsDefault ? t("Usa o padrão") : t("Proteções próprias")}
                                </span>
                                {canManage && (
                                    <Button
                                        variant="secondary"
                                        size="sm"
                                        disabled={guardrailsIsDefault && guardrails === defaultGuardrails}
                                        onClick={() => setGuardrails(defaultGuardrails)}
                                    >
                                        {t("Restaurar padrão")}
                                    </Button>
                                )}
                            </div>
                        </>
                    )}
                    <div className="content-filter-block">
                        <h4 className="content-filter-block__title">{t("Filtro de conteúdo")}</h4>
                        <p className="assistant-step__hint">
                            {t("Conferido por código, sem depender da IA. As regras da empresa, na página Configurações, sempre valem; aqui você só soma regras deste agente.")}
                            {!canManage && ` ${t("Só quem gerencia os Agentes muda.")}`}
                        </p>
                        <ContentFilterFields idPrefix="assistant-editor-filter" scope="agent" draft={filter} readOnly={!canManage} onChange={setFilter} />
                    </div>
                </EditorSection>
            </div>
        </AssistantFormDialog>
    );
}
