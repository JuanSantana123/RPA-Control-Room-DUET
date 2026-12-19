// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "ASSISTENTES"
// ============================================================
//
// Assistants:create cria assistentes e edita os próprios.
// Assistants:manage edita todos, publica, despublica e exclui.
//
// Assistente novo nasce despublicado. Quem pode usar é definido
// pelos perfis marcados; o servidor confere a cada pergunta.
// Quando o provedor roda na nuvem, o formulário avisa que
// trechos dos arquivos das fontes serão enviados a ele.
//
// Dois modos (definidos pela Fonte, não pelo assistente):
// - ferramentas: a IA do Lion (provedor) chama as funções das
//   fontes e escreve a resposta; várias fontes juntas;
// - responder: o código da Fonte escreve a resposta sozinho; a
//   IA do Lion não é usada e a Fonte fica sozinha no assistente.
//
// Pastas organizam os assistentes em árvore. Só Assistants:manage
// cria, renomeia e exclui pastas; o servidor confere.
//
// Rascunho e versões: editar muda só o rascunho; Publicar cria a
// versão nova que quem conversa passa a usar. "Testar rascunho" e
// "Versões" ficam em diálogos próprios.
//
// Máquinas de IA: o assistente escolhe em quais Devices (Função IA
// ou RPA e IA) o chat e as fontes dele rodam. Nada vem marcado e
// máquina nova não entra sozinha; "Marcar todas" só marca as que
// estão na lista. Sem ao menos uma, o servidor não publica.
//
// "Pode agir": desligado por padrão. Ligar pede a permissão
// Assistants:act e digitar PODE AGIR; desligar é livre. Com ele
// desligado, um provedor que age é recusado pelo servidor.
// ============================================================

import { FolderPlus, Pencil, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { usePollingTask } from "../../../hooks/async/usePollingTask";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    AiDeviceOption,
    AssistantAdminItem,
    AssistantSave,
    FolderItem,
    ProviderItem,
    PublishWait,
    RoleOption,
    SourceItem,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { FolderEditorDialog } from "../../ui/FolderEditorDialog";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import { AssistantDevicesDialog, AssistantPublishDialog } from "./AssistantDevicesDialog";
import AssistantFolderTree, { type AssistantTreeItem } from "./AssistantFolderTree";
import {
    AI_ROLE_LABELS,
    CAN_ACT_CONFIRMATION,
    DATA_WARNING,
    optionalNumber,
    optionalNumberError,
    sourceAnswersAlone,
} from "./assistantEditorRules";
import AssistantFormDialog from "./AssistantFormDialog";
import { CheckList, FormStep } from "./AssistantFormParts";
import { folderOptions, folderPath, formatFolderPath } from "./assistantFolders";
import AssistantGuide from "./AssistantGuide";
import AssistantCatalog, { AssistantSummary } from "./AssistantCatalog";
import { AgentHeaderActions } from "./agentUi";
import AssistantEditorDialog from "./AssistantEditorDialog";
import { AssistantDraftTestDialog, AssistantReleasesDialog } from "./AssistantReleaseDialogs";
import { SOURCE_MODE_LABELS } from "./assistantFormat";

function AssistantDialog({
    current,
    initialFolderId,
    roles,
    providers,
    sources,
    folders,
    aiDevices,
    canAct,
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
    canAct: boolean;
    onSave: (payload: AssistantSave) => Promise<void>;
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
    const wasActing = Boolean(current?.can_act);
    const [acting, setActing] = useState(wasActing);
    const [actingConfirmation, setActingConfirmation] = useState("");
    // Só pede a confirmação ao ligar; quem já age ou vai desligar não digita nada.
    const turningOn = acting && !wasActing;
    const actingConfirmed = !turningOn || actingConfirmation.trim() === CAN_ACT_CONFIRMATION;
    const maxToolCallsError = optionalNumberError(maxToolCalls, 1);
    const deadlineError = optionalNumberError(deadline, 10);
    const provider = providers.find((item) => item.id === providerId) ?? null;
    const nameError = name.trim() ? "" : "Informe o nome.";
    const sourcesById = new Map(sources.map((source) => [source.id, source]));
    const selectedSources = sourceIds.map((id) => sourcesById.get(id)).filter((source): source is SourceItem => Boolean(source));
    const responderSource = selectedSources.find(sourceAnswersAlone) ?? null;
    const toolNames = selectedSources.flatMap((source) => source.current_version?.tools.map((tool) => tool.name) ?? []);
    const options = folderOptions(folders);
    const aiDevicesById = new Map(aiDevices.map((device) => [device.agent_id, device]));
    // Marcadas que saíram da lista (excluídas ou sem Função IA): aparecem para desmarcar.
    const missingAiDeviceIds = aiDeviceIds.filter((id) => !aiDevicesById.has(id));
    const aiDeviceItems = [
        ...aiDevices.map((device) => ({ id: device.agent_id, name: device.name })),
        ...missingAiDeviceIds.map((id) => ({ id, name: id })),
    ];
    const allAiDevicesMarked = aiDevices.every((device) => aiDeviceIds.includes(device.agent_id));

    return (
        <AssistantFormDialog
            idPrefix="assistant-edit"
            eyebrow={current ? "Editar agente" : "Novo agente"}
            title={current ? current.name : "Criar agente"}
            description="Preencha os 7 passos. Salvar muda só o rascunho; para quem conversa usar, clique em Publicar na lista."
            submitLabel={current ? "Salvar agente" : "Criar agente"}
            errorTitle="Agente não salvo"
            submitDisabled={Boolean(nameError) || Boolean(maxToolCallsError) || Boolean(deadlineError) || !actingConfirmed}
            wide
            onClose={onClose}
            onSubmit={() => onSave({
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
                confirmation: turningOn ? actingConfirmation.trim() : null,
                ai_device_ids: aiDeviceIds,
            })}
        >
            <FormStep number={1} title="Nome e pasta">
                <TextField
                    id="assistant-edit-name"
                    label="Nome"
                    maxLength={80}
                    required
                    value={name}
                    error={name ? nameError : ""}
                    onChange={(event) => setName(event.target.value)}
                />
                <TextField
                    id="assistant-edit-description"
                    label="Descrição"
                    description="Aparece para quem conversa com o agente."
                    maxLength={500}
                    value={description}
                    onChange={(event) => setDescription(event.target.value)}
                />
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-edit-folder">Pasta</label>
                    <PremiumSelect
                        id="assistant-edit-folder"
                        aria-label="Pasta"
                        aria-describedby="assistant-edit-folder-path"
                        value={folderId === null ? "" : String(folderId)}
                        onChange={(event) => setFolderId(event.target.value ? Number(event.target.value) : null)}
                    >
                        <option value="">Sem pasta</option>
                        {options.map((option) => (
                            <option key={option.id} value={option.id}>
                                {`${"— ".repeat(Math.min(option.depth, 4))}${option.name}`}
                            </option>
                        ))}
                    </PremiumSelect>
                    <p className="ui-field__description" id="assistant-edit-folder-path">
                        {`Fica em: ${formatFolderPath(folderPath(folders, folderId))}`}
                    </p>
                </div>
            </FormStep>

            <FormStep number={2} title="O que ele sabe" hint="Escolha as fontes de conhecimento que o agente consulta.">
                <CheckList
                    legend="Fontes de conhecimento"
                    hint={`Uma fonte do tipo "${SOURCE_MODE_LABELS.responder}" precisa ficar sozinha no agente.`}
                    empty="Nenhuma fonte cadastrada. Quem administra cadastra em Ferramentas, na área Fontes Python."
                    items={sources}
                    selected={sourceIds}
                    onChange={setSourceIds}
                    isDisabled={(source) => (responderSource ? true : sourceIds.length > 0 && sourceAnswersAlone(source))}
                    noteFor={(source) => {
                        if (!source.current_version) return "Sem versão: envie o ZIP antes de publicar o agente.";
                        if (sourceAnswersAlone(source)) return `${SOURCE_MODE_LABELS.responder}: o código escreve a resposta com a IA dele.`;
                        return `${SOURCE_MODE_LABELS.tools}: ${source.current_version.tools.map((tool) => tool.name).join(", ")}.`;
                    }}
                />
            </FormStep>

            <FormStep number={3} title="Quem escreve a resposta">
                {responderSource ? (
                    <>
                        <div className="assistant-mode" role="status" aria-live="polite">
                            <strong>{`A fonte "${responderSource.name}" responde sozinha`}</strong>
                            <p>O código dela escreve a resposta com a IA dele. Não precisa de provedor.</p>
                            <p>
                                {responderSource.vault_credential_name
                                    ? `A chave que o código usa fica no Cofre, na credencial "${responderSource.vault_credential_name}".`
                                    : "A fonte não tem credencial do Cofre. Se o código precisa de chave, ligue uma em Fontes de conhecimento > Editar."}
                            </p>
                        </div>
                        <FeedbackBanner tone="warning" title="Dados enviados pelo código da fonte" message={DATA_WARNING} />
                    </>
                ) : (
                    <>
                        <div className="ui-field">
                            <label className="ui-field__label" htmlFor="assistant-edit-provider">Provedor de IA</label>
                            <PremiumSelect
                                id="assistant-edit-provider"
                                aria-label="Provedor de IA"
                                aria-describedby="assistant-edit-provider-hint"
                                value={providerId === null ? "" : String(providerId)}
                                onChange={(event) => setProviderId(event.target.value ? Number(event.target.value) : null)}
                            >
                                <option value="">Nenhum (não pode ser publicado)</option>
                                {providers.map((item) => (
                                    <option key={item.id} value={item.id}>{`${item.name} · ${item.model}`}</option>
                                ))}
                            </PremiumSelect>
                            <p className="ui-field__description" id="assistant-edit-provider-hint" role="status" aria-live="polite">
                                {selectedSources.length
                                    ? `A IA do Lion lê a pergunta, chama as funções das fontes (até 5 vezes) e escreve a resposta citando os arquivos. Funções: ${toolNames.join(", ") || "nenhuma"}.`
                                    : "A IA do Lion lê a pergunta, chama as funções das fontes e escreve a resposta citando os arquivos."}
                            </p>
                        </div>
                        {provider?.runs_in_cloud && (
                            <FeedbackBanner
                                tone="warning"
                                title="Este provedor roda na nuvem"
                                message={`Trechos dos arquivos das fontes e as perguntas serão enviados a ${provider.name} para gerar as respostas.`}
                            />
                        )}
                    </>
                )}
            </FormStep>

            <FormStep number={4} title="Como responder">
                {responderSource ? (
                    <p className="assistant-step__hint">
                        {`Numa fonte do tipo "${SOURCE_MODE_LABELS.responder}", o jeito de responder fica no código da fonte. Para mudar, a TI publica uma versão nova do ZIP.`}
                    </p>
                ) : (
                    <TextAreaField
                        id="assistant-edit-instructions"
                        label="Instruções"
                        description="Regras deste agente. Ex.: Responda só com o que estiver nos documentos. Se não encontrar, diga que não encontrou e indique o contato do RH. Sem uma regra assim, a IA pode completar com conhecimento geral, avisando que não é regra da empresa."
                        rows={4}
                        maxLength={8000}
                        value={instructions}
                        onChange={(event) => setInstructions(event.target.value)}
                    />
                )}
                {!responderSource && (
                    <div className="assistant-limits">
                        <TextField
                            id="assistant-edit-max-tool-calls"
                            label="Consultas às fontes por pergunta (opcional)"
                            description={`Vazio: usa o valor da página Configurações.${current ? ` Hoje vale ${current.effective_max_tool_calls}.` : ""}`}
                            inputMode="numeric"
                            maxLength={4}
                            value={maxToolCalls}
                            error={maxToolCallsError}
                            onChange={(event) => setMaxToolCalls(event.target.value)}
                        />
                        <TextField
                            id="assistant-edit-deadline"
                            label="Tempo total da pergunta, em segundos (opcional)"
                            description={`Vazio: usa o valor da página Configurações.${current ? ` Hoje vale ${current.effective_answer_deadline_seconds} s.` : ""}`}
                            inputMode="numeric"
                            maxLength={5}
                            value={deadline}
                            error={deadlineError}
                            onChange={(event) => setDeadline(event.target.value)}
                        />
                    </div>
                )}
            </FormStep>

            <FormStep number={5} title="Pode agir" hint="Agir é mudar algo em um sistema: clicar, enviar, gravar.">
                <Switch
                    label="Pode agir"
                    description={canAct || wasActing
                        ? "Desligado: o agente só consulta e responde. Ligado: ele pode pedir para agir, e cada ação espera Aprovar ou Negar de quem conversa."
                        : "Para ligar, é preciso a permissão Agir dos Agentes. Peça a quem administra o Lion."}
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
                            title="O agente poderá mudar coisas nos sistemas"
                            message="Cada ação aparece no chat e só acontece depois de Aprovar. Sem resposta no prazo, a ação é negada. A mudança fica na auditoria."
                        />
                        <TextField
                            id="assistant-edit-can-act-confirmation"
                            label={`Digite ${CAN_ACT_CONFIRMATION} para confirmar`}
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
                        {`O provedor "${provider.name}" age. Ligue Pode agir ou escolha outro provedor; sem isso, o Lion não salva.`}
                    </p>
                )}
            </FormStep>

            <FormStep
                number={6}
                title="Em quais máquinas de IA roda"
                hint="O chat e as fontes deste agente rodam só nas máquinas marcadas. Máquina nova não entra sozinha: marque aqui."
            >
                <CheckList
                    legend="Máquinas de IA"
                    hint="Só aparecem Devices com Função IA ou RPA e IA. Com mais de uma marcada, o Lion usa a menos ocupada."
                    empty="Nenhum Device com Função IA ou RPA e IA. Quem administra muda a Função em Devices."
                    items={aiDeviceItems}
                    selected={aiDeviceIds}
                    onChange={setAiDeviceIds}
                    noteFor={(item) => {
                        const device = aiDevicesById.get(item.id);
                        if (!device) return "Não é mais máquina de IA ou foi excluída. Desmarque para salvar.";
                        const role = AI_ROLE_LABELS[device.workload_role];
                        return device.available ? `${role} · disponível agora.` : `${role} · fora do ar agora: não atende até voltar.`;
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
                            Marcar todas
                        </Button>
                    </div>
                )}
                {aiDeviceIds.length === 0 && (
                    <p className="mcp-role-picker__warning" role="status">Sem máquina marcada, o agente não pode ser testado nem publicado.</p>
                )}
            </FormStep>

            <FormStep number={7} title="Quem pode usar">
                <CheckList
                    legend="Perfis que podem usar"
                    hint="A pessoa também precisa da permissão Assistants:use."
                    empty="Nenhum perfil de acesso cadastrado."
                    items={roles}
                    selected={roleIds}
                    onChange={setRoleIds}
                />
                {roleIds.length === 0 && (
                    <p className="mcp-role-picker__warning" role="status">Sem perfis, ninguém consegue usar este agente.</p>
                )}
            </FormStep>
        </AssistantFormDialog>
    );
}

// newScreens: chave "Telas novas de Agentes". Desligada, tudo fica como antes.
export default function AssistantsAdminPanel({
    canManage,
    canAct = false,
    newScreens = false,
}: {
    canManage: boolean;
    canAct?: boolean;
    newScreens?: boolean;
}) {
    const { confirm, notify } = useInteraction();
    const assistants = useMcpResource(baboonAssistantsApi.listAssistants, {
        enabled: true,
        errorMessage: "Não foi possível carregar os agentes.",
    });
    const roles = useMcpResource(baboonAssistantsApi.listRoles, {
        enabled: true,
        errorMessage: "Não foi possível carregar os perfis.",
    });
    const providers = useMcpResource(baboonAssistantsApi.providerOptions, {
        enabled: true,
        errorMessage: "Não foi possível carregar os provedores.",
    });
    const sources = useMcpResource(baboonAssistantsApi.sourceOptions, {
        enabled: true,
        errorMessage: "Não foi possível carregar as fontes.",
    });
    const folders = useMcpResource(baboonAssistantsApi.listFolders, {
        enabled: true,
        errorMessage: "Não foi possível carregar as pastas.",
    });
    const aiDevices = useMcpResource(baboonAssistantsApi.aiDeviceOptions, {
        enabled: true,
        errorMessage: "Não foi possível carregar as máquinas de IA.",
    });
    // Só o editor novo usa bases e responsável; com a chave desligada nada é pedido.
    const knowledgeBases = useMcpResource(baboonAssistantsApi.listKnowledgeBases, {
        enabled: Boolean(newScreens),
        errorMessage: "Não foi possível carregar as bases de conhecimento.",
    });
    const owners = useMcpResource(baboonAssistantsApi.listOwnerOptions, {
        enabled: Boolean(newScreens),
        errorMessage: "Não foi possível carregar os usuários.",
    });
    // Servidores MCP: falha = o editor abre sem eles e não mexe nas ligações salvas.
    const mcpServers = useMcpResource(baboonAssistantsApi.mcpServerOptions, {
        enabled: Boolean(newScreens),
        errorMessage: "Não foi possível carregar os servidores MCP.",
    });
    const [editing, setEditing] = useState<AssistantAdminItem | "new" | null>(null);
    const [publishing, setPublishing] = useState<AssistantAdminItem | null>(null);
    const [devicesOf, setDevicesOf] = useState<AssistantAdminItem | null>(null);
    const [releasesOf, setReleasesOf] = useState<AssistantAdminItem | null>(null);
    const [testingDraft, setTestingDraft] = useState<AssistantAdminItem | null>(null);
    const [busyId, setBusyId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const [selectedFolder, setSelectedFolder] = useState<number | null>(null);
    const [folderEditor, setFolderEditor] = useState<
        { mode: "create" | "rename"; id: number | null; name: string; parentId: number | null } | null
    >(null);
    const [folderBusy, setFolderBusy] = useState(false);
    const [favoriteBusyId, setFavoriteBusyId] = useState<number | null>(null);
    // Proteções padrão: só o editor novo usa. Falha = editor deixa as proteções como estão.
    const capabilities = useMcpResource(baboonAssistantsApi.capabilities, {
        enabled: newScreens,
        errorMessage: "Não foi possível carregar as proteções padrão.",
    });

    // Base criada ou usuário novo desde a última abertura entra na lista do editor.
    const openEditor = (target: AssistantAdminItem | "new") => {
        if (newScreens) {
            void knowledgeBases.reload();
            void owners.reload();
            void mcpServers.reload();
        }
        setEditing(target);
    };

    const roleNames = new Map((roles.data ?? []).map((role) => [role.id, role.name]));
    const sourceNames = new Map((sources.data ?? []).map((source) => [source.id, source.name]));
    const providerNames = new Map((providers.data ?? []).map((provider) => [provider.id, provider.name]));
    const aiDeviceNames = new Map((aiDevices.data ?? []).map((device) => [device.agent_id, device.name]));
    const allAssistants = assistants.data ?? [];
    const folderList = folders.data ?? [];
    const folderIds = new Set(folderList.map((folder) => folder.id));
    const currentFolder = selectedFolder !== null && folderIds.has(selectedFolder) ? selectedFolder : null;
    const list = currentFolder === null ? allAssistants : allAssistants.filter((item) => item.folder_id === currentFolder);
    const optionsReady = Boolean(roles.data && providers.data && sources.data && folders.data && aiDevices.data)
        // Telas novas: o editor também espera as proteções padrão (ou a falha delas).
        && (!newScreens || Boolean(capabilities.data || capabilities.error));
    const loadError = assistants.error || roles.error || providers.error || sources.error || folders.error || aiDevices.error;
    const liveWithoutAiDevices = allAssistants.filter((item) => item.live_without_ai_devices).length;

    const treeItems = useMemo<AssistantTreeItem[]>(() => {
        const counts = new Map<number, number>();
        for (const item of assistants.data ?? []) {
            if (item.folder_id !== null) counts.set(item.folder_id, (counts.get(item.folder_id) ?? 0) + 1);
        }
        return (folders.data ?? []).map((folder) => ({
            id: String(folder.id),
            parentId: folder.parent_id === null ? null : String(folder.parent_id),
            name: folder.name,
            count: counts.get(folder.id) ?? 0,
        }));
    }, [assistants.data, folders.data]);

    const reloadAll = async () => {
        await Promise.all([assistants.reload(), roles.reload(), providers.reload(), sources.reload(), folders.reload(), aiDevices.reload()]);
    };

    const saveFolder = async () => {
        if (!folderEditor) return;
        setFolderBusy(true);
        setActionError("");
        try {
            const payload = { name: folderEditor.name.trim(), parent_id: folderEditor.parentId };
            const saved = folderEditor.mode === "create" || folderEditor.id === null
                ? await baboonAssistantsApi.createFolder(payload)
                : await baboonAssistantsApi.updateFolder(folderEditor.id, payload);
            folders.replace((current) => [...(current ?? []).filter((entry) => entry.id !== saved.id), saved]);
            setSelectedFolder(saved.id);
            setFolderEditor(null);
            notify({ title: folderEditor.mode === "create" ? "Pasta criada" : "Pasta renomeada", message: saved.name, tone: "success" });
        } catch (err) {
            setFolderEditor(null);
            setActionError(getApiErrorMessage(err, "Não foi possível salvar a pasta."));
        } finally {
            setFolderBusy(false);
        }
    };

    const removeFolder = async (folder: FolderItem) => {
        const accepted = await confirm({
            title: "Excluir pasta?",
            description: "Só pastas vazias podem ser excluídas: sem subpastas e sem agentes. Nenhum agente é apagado.",
            detail: formatFolderPath(folderPath(folderList, folder.id)),
            confirmLabel: "Excluir pasta",
            tone: "danger",
        });
        if (!accepted) return;
        setFolderBusy(true);
        setActionError("");
        try {
            await baboonAssistantsApi.deleteFolder(folder.id);
            folders.replace((current) => (current ?? []).filter((entry) => entry.id !== folder.id));
            setSelectedFolder(folder.parent_id);
            notify({ title: "Pasta excluída", message: folder.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir a pasta."));
        } finally {
            setFolderBusy(false);
        }
    };
    const selectedFolderItem = folderList.find((folder) => folder.id === currentFolder) ?? null;

    const upsert = (item: AssistantAdminItem) => {
        assistants.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== item.id);
            return [...others, item].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
        });
    };

    const publish = async (item: AssistantAdminItem, waitFor: PublishWait) => {
        const updated = await baboonAssistantsApi.publishAssistant(item.id, { published: true, wait_for: waitFor });
        upsert(updated);
        setPublishing(null);
        if (updated.pending_version) {
            notify({ title: `Preparando a v${updated.pending_version}`, message: `${updated.name}: instalando nas máquinas de IA.`, tone: "info" });
            setDevicesOf(updated);
        } else {
            notify({
                title: "Agente publicado",
                message: updated.published_version ? `${updated.name} · v${updated.published_version}` : updated.name,
                tone: "success",
            });
        }
    };

    const changePublication = async (
        item: AssistantAdminItem, run: () => Promise<AssistantAdminItem>, title: string,
    ) => {
        setBusyId(item.id);
        setActionError("");
        try {
            const updated = await run();
            upsert(updated);
            notify({ title, message: updated.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível mudar a publicação."));
        } finally {
            setBusyId(null);
        }
    };

    const cancelPublication = async (item: AssistantAdminItem) => {
        const accepted = await confirm({
            title: `Cancelar a publicação da v${item.pending_version}?`,
            description: item.published
                ? `A v${item.published_version} continua respondendo. O rascunho não muda.`
                : "O agente continua sem publicação. O rascunho não muda.",
            detail: item.name,
            confirmLabel: "Cancelar publicação",
            cancelLabel: "Voltar",
            tone: "danger",
        });
        if (accepted) await changePublication(item, () => baboonAssistantsApi.cancelPublication(item.id), "Publicação cancelada");
    };

    // Versão esperando máquinas entra no ar sozinha, sem ninguém clicar.
    const refreshAssistants = async (signal?: AbortSignal) => {
        try {
            const next = await baboonAssistantsApi.listAssistants(signal);
            if (!signal?.aborted) assistants.replace(() => next);
        } catch {
            // Mantém a lista; a próxima leitura tenta de novo.
        }
    };
    usePollingTask(refreshAssistants, {
        enabled: busyId === null && list.some((item) => item.pending_version),
        intervalMs: 5000,
    });

    const unpublish = async (item: AssistantAdminItem) => {
        const accepted = await confirm({
            title: "Retirar publicação?",
            description: "Quem conversa deixa de ver este agente. As conversas e as versões ficam guardadas; publique de novo quando quiser.",
            detail: item.name,
            confirmLabel: "Retirar publicação",
            tone: "danger",
        });
        if (accepted) {
            await changePublication(item, () => baboonAssistantsApi.publishAssistant(item.id, { published: false }), "Agente despublicado");
        }
    };

    const duplicate = async (item: AssistantAdminItem) => {
        setBusyId(item.id);
        setActionError("");
        try {
            const copy = await baboonAssistantsApi.duplicateAssistant(item.id);
            upsert(copy);
            notify({ title: "Agente duplicado", message: `${copy.name} foi criado sem publicação.`, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível duplicar o agente."));
        } finally {
            setBusyId(null);
        }
    };

    const toggleFavorite = async (item: AssistantAdminItem) => {
        setFavoriteBusyId(item.id);
        setActionError("");
        try {
            await baboonAssistantsApi.setFavorite(item.id, !item.is_favorite);
            assistants.replace((current) => (current ?? []).map((entry) => (
                entry.id === item.id ? { ...entry, is_favorite: !item.is_favorite } : entry
            )));
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível mudar o favorito."));
        } finally {
            setFavoriteBusyId(null);
        }
    };

    const saveAssistant = async (current: AssistantAdminItem | "new", payload: AssistantSave) => {
        const saved = current === "new"
            ? await baboonAssistantsApi.createAssistant(payload)
            // Versão aberta, como veio da API: se outra pessoa salvou
            // depois, a API recusa (409) e o formulário continua aberto.
            : await baboonAssistantsApi.updateAssistant(current.id, {
                ...payload,
                expected_updated_at: current.updated_at,
            });
        upsert(saved);
        setEditing(null);
        notify({
            title: current === "new" ? "Agente criado" : "Agente salvo",
            message: current === "new" ? `${saved.name} foi criado sem publicação.` : saved.name,
            tone: "success",
        });
        return saved;
    };

    const remove = async (item: AssistantAdminItem) => {
        const accepted = await confirm({
            title: "Excluir agente?",
            description: "O agente e todas as conversas dele serão apagados. Não há como recuperar.",
            detail: item.name,
            confirmLabel: "Excluir agente",
            tone: "danger",
            requireText: { expected: item.name, label: "Digite o nome do agente para confirmar" },
        });
        if (!accepted) return;
        setBusyId(item.id);
        setActionError("");
        try {
            await baboonAssistantsApi.deleteAssistant(item.id);
            assistants.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            notify({ title: "Agente excluído", message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir o agente."));
        } finally {
            setBusyId(null);
        }
    };

    return (
        <section className="agent-page-section" aria-label="Agentes">
            <AgentHeaderActions>
                <Button variant="ghost" size="md" busy={assistants.loading} loadingLabel="Atualizando" onClick={() => void reloadAll()}>
                    <RefreshCw size={15} aria-hidden="true" />Atualizar
                </Button>
                <Button variant="primary" size="md" disabled={!optionsReady} onClick={() => openEditor("new")}>
                    <Plus size={15} aria-hidden="true" />
                    {currentFolder === null ? "Novo agente" : "Novo agente aqui"}
                </Button>
            </AgentHeaderActions>
            {loadError && (
                <FeedbackBanner
                    tone="error"
                    title="Agentes desatualizados"
                    message={loadError}
                    action={{ label: "Tentar de novo", onClick: reloadAll }}
                />
            )}
            {actionError && (
                <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />
            )}

            {liveWithoutAiDevices > 0 && (
                <FeedbackBanner
                    tone="warning"
                    title={liveWithoutAiDevices === 1 ? "1 agente publicado não responde" : `${liveWithoutAiDevices} agentes publicados não respondem`}
                    message="A versão publicada não tem máquina de IA escolhida. Quem conversa vê um aviso. Clique em Editar, marque as máquinas e publique de novo."
                />
            )}

            <AssistantSummary items={allAssistants} />

            <AssistantGuide />

            <div className="assistant-admin">
            <aside className="assistant-admin__folders" aria-label="Pastas dos agentes">
                <AssistantFolderTree
                    idPrefix="assistant-admin-folders"
                    label="Pastas dos agentes"
                    items={treeItems}
                    rootLabel="Todos os agentes"
                    rootCount={allAssistants.length}
                    selectedId={currentFolder === null ? null : String(currentFolder)}
                    onSelect={(id) => setSelectedFolder(id === null ? null : Number(id))}
                    footer={canManage ? (
                        <div className="assistant-tree__actions">
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={!folders.data || folderBusy}
                                onClick={() => setFolderEditor({ mode: "create", id: null, name: "", parentId: currentFolder })}
                            >
                                <FolderPlus size={15} aria-hidden="true" />
                                {currentFolder === null ? "Nova pasta" : "Nova subpasta"}
                            </Button>
                            {selectedFolderItem && (
                                <>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        disabled={folderBusy}
                                        onClick={() => setFolderEditor({
                                            mode: "rename",
                                            id: selectedFolderItem.id,
                                            name: selectedFolderItem.name,
                                            parentId: selectedFolderItem.parent_id,
                                        })}
                                    >
                                        <Pencil size={15} aria-hidden="true" />Renomear
                                    </Button>
                                    <Button variant="ghost" size="sm" disabled={folderBusy} onClick={() => void removeFolder(selectedFolderItem)}>
                                        <Trash2 size={15} aria-hidden="true" />Excluir pasta
                                    </Button>
                                </>
                            )}
                        </div>
                    ) : undefined}
                />
            </aside>
            <div className="assistant-admin__list">
            <AssistantCatalog
                items={list}
                loading={assistants.loading}
                folders={folderList}
                providerNames={providerNames}
                sourceNames={sourceNames}
                roleNames={roleNames}
                aiDeviceNames={aiDeviceNames}
                inFolder={currentFolder !== null}
                canManage={canManage}
                optionsReady={optionsReady}
                busyId={busyId}
                favoriteBusyId={favoriteBusyId}
                onEdit={openEditor}
                onTest={setTestingDraft}
                onReleases={setReleasesOf}
                onDuplicate={(item) => void duplicate(item)}
                onFavorite={(item) => void toggleFavorite(item)}
                onPublish={setPublishing}
                onCancelPublication={(item) => void cancelPublication(item)}
                onDevices={setDevicesOf}
                onUnpublish={(item) => void unpublish(item)}
                onRemove={(item) => void remove(item)}
            />
            </div>
            </div>

            {folderEditor && (
                <FolderEditorDialog
                    idPrefix="assistant-folder-editor"
                    mode={folderEditor.mode}
                    eyebrow="Pastas dos agentes"
                    rootLabel="Agentes"
                    name={folderEditor.name}
                    parentId={folderEditor.parentId}
                    options={folderOptions(folderList)}
                    busy={folderBusy}
                    placeholder="Ex.: Recursos Humanos"
                    onNameChange={(value) => setFolderEditor((current) => (current ? { ...current, name: value } : current))}
                    onParentChange={(parentId) => setFolderEditor((current) => (current ? { ...current, parentId } : current))}
                    onSubmit={() => void saveFolder()}
                    onCancel={() => setFolderEditor(null)}
                />
            )}

            {/* Espera as proteções padrão (ou a falha) para o editor abrir já com o texto certo. */}
            {newScreens && editing && roles.data && providers.data && sources.data && folders.data && aiDevices.data
                && (capabilities.data || capabilities.error) && (knowledgeBases.data || knowledgeBases.error)
                && (owners.data || owners.error) && (mcpServers.data || mcpServers.error) && (
                <AssistantEditorDialog
                    current={editing === "new" ? null : editing}
                    initialFolderId={currentFolder}
                    roles={roles.data}
                    providers={providers.data}
                    sources={sources.data}
                    folders={folders.data}
                    aiDevices={aiDevices.data}
                    knowledgeBases={knowledgeBases.data ?? []}
                    mcpServers={mcpServers.data ?? null}
                    owners={owners.data}
                    canAct={canAct}
                    canManage={canManage}
                    defaultGuardrails={capabilities.data?.default_guardrails ?? null}
                    onClose={() => setEditing(null)}
                    onSave={async (payload, options) => {
                        const saved = await saveAssistant(editing, payload);
                        if (options.thenTest) setTestingDraft(saved);
                    }}
                />
            )}

            {!newScreens && editing && roles.data && providers.data && sources.data && folders.data && aiDevices.data && (
                <AssistantDialog
                    current={editing === "new" ? null : editing}
                    initialFolderId={currentFolder}
                    roles={roles.data}
                    providers={providers.data}
                    sources={sources.data}
                    folders={folders.data}
                    aiDevices={aiDevices.data}
                    canAct={canAct}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createAssistant(payload)
                            // Versão aberta, como veio da API: se outra pessoa salvou
                            // depois, a API recusa (409) e o formulário continua aberto.
                            : await baboonAssistantsApi.updateAssistant(editing.id, {
                                ...payload,
                                expected_updated_at: editing.updated_at,
                            });
                        upsert(saved);
                        setEditing(null);
                        notify({
                            title: editing === "new" ? "Agente criado" : "Agente salvo",
                            message: editing === "new" ? `${saved.name} foi criado sem publicação.` : saved.name,
                            tone: "success",
                        });
                    }}
                />
            )}

            {publishing && (
                <AssistantPublishDialog
                    assistant={publishing}
                    onPublish={(waitFor) => publish(publishing, waitFor)}
                    onClose={() => setPublishing(null)}
                />
            )}

            {devicesOf && (
                <AssistantDevicesDialog
                    assistant={devicesOf}
                    aiDevices={aiDevices.data ?? []}
                    canManage={canManage}
                    onChanged={() => void refreshAssistants()}
                    onClose={() => setDevicesOf(null)}
                />
            )}

            {releasesOf && (
                <AssistantReleasesDialog
                    assistant={releasesOf}
                    canManage={canManage}
                    onClose={() => setReleasesOf(null)}
                    onRestored={(updated, versionNumber) => {
                        upsert(updated);
                        notify({ title: `Agora quem conversa usa a v${versionNumber}`, message: updated.name, tone: "success" });
                    }}
                />
            )}

            {testingDraft && (
                <AssistantDraftTestDialog assistant={testingDraft} newScreens={Boolean(newScreens)} onClose={() => setTestingDraft(null)} />
            )}
        </section>
    );
}
