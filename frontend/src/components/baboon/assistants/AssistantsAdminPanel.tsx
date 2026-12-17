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

import { Bot, Database, FlaskConical, Folder, FolderPlus, History, Pencil, Plus, RefreshCw, Server, ShieldCheck, Trash2 } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    AiDeviceOption,
    AssistantAdminItem,
    AssistantSave,
    FolderItem,
    ProviderItem,
    RoleOption,
    SourceItem,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { FolderEditorDialog } from "../../ui/FolderEditorDialog";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import AssistantFolderTree, { type AssistantTreeItem } from "./AssistantFolderTree";
import AssistantFormDialog from "./AssistantFormDialog";
import { folderOptions, folderPath, formatFolderPath } from "./assistantFolders";
import AssistantGuide from "./AssistantGuide";
import { AssistantDraftTestDialog, AssistantReleasesDialog } from "./AssistantReleaseDialogs";
import { SOURCE_MODE_LABELS, formatAssistantDate } from "./assistantFormat";

const CAN_ACT_CONFIRMATION = "PODE AGIR";
const DATA_WARNING = "O Lion não controla para onde o código da fonte envia os dados; isso é responsabilidade da TI que publicou a fonte.";

function sourceAnswersAlone(source: SourceItem | undefined): boolean {
    return source?.current_version?.mode === "responder";
}

const AI_ROLE_LABELS: Record<AiDeviceOption["workload_role"], string> = {
    ai: "Função IA",
    rpa_ai: "Função RPA e IA",
};

function CheckList<K extends number | string, T extends { id: K; name: string }>({
    legend,
    hint,
    empty,
    items,
    selected,
    onChange,
    isDisabled,
    noteFor,
}: {
    legend: string;
    hint: string;
    empty: string;
    items: T[];
    selected: K[];
    onChange: (next: K[]) => void;
    isDisabled?: (item: T) => boolean;
    noteFor?: (item: T) => string;
}) {
    return (
        <fieldset className="mcp-role-picker">
            <legend>{legend}</legend>
            <p className="mcp-role-picker__hint">{hint}</p>
            {items.length === 0 ? (
                <p className="mcp-role-picker__hint">{empty}</p>
            ) : (
                <div className="mcp-role-picker__options">
                    {items.map((item) => (
                        <label key={item.id} className="mcp-role-option">
                            <input
                                type="checkbox"
                                disabled={!selected.includes(item.id) && Boolean(isDisabled?.(item))}
                                checked={selected.includes(item.id)}
                                onChange={(event) => onChange(
                                    event.target.checked
                                        ? [...selected, item.id]
                                        : selected.filter((id) => id !== item.id),
                                )}
                            />
                            <span>
                                {item.name}
                                {noteFor?.(item) && <small className="assistant-option-note">{noteFor(item)}</small>}
                            </span>
                        </label>
                    ))}
                </div>
            )}
        </fieldset>
    );
}

function FormStep({ number, title, hint, children }: { number: number; title: string; hint?: string; children: ReactNode }) {
    return (
        <section className="assistant-step" aria-label={`Passo ${number}: ${title}`}>
            <h3 className="assistant-step__title">
                <span className="assistant-step__number" aria-hidden="true">{number}</span>
                {title}
            </h3>
            {hint && <p className="assistant-step__hint">{hint}</p>}
            {children}
        </section>
    );
}

// Campo opcional de número: vazio = usa a aba Configurações.
function optionalNumber(text: string): number | null {
    const trimmed = text.trim();
    return trimmed ? Number(trimmed) : null;
}

function optionalNumberError(text: string, min: number): string {
    const trimmed = text.trim();
    if (!trimmed) return "";
    return /^\d+$/.test(trimmed) && Number(trimmed) >= min ? "" : `Use um número inteiro a partir de ${min}, ou deixe vazio.`;
}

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
                    empty="Nenhuma fonte cadastrada. Quem administra cadastra na aba Fontes de conhecimento."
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
                            description={`Vazio: usa o valor da aba Configurações.${current ? ` Hoje vale ${current.effective_max_tool_calls}.` : ""}`}
                            inputMode="numeric"
                            maxLength={4}
                            value={maxToolCalls}
                            error={maxToolCallsError}
                            onChange={(event) => setMaxToolCalls(event.target.value)}
                        />
                        <TextField
                            id="assistant-edit-deadline"
                            label="Tempo total da pergunta, em segundos (opcional)"
                            description={`Vazio: usa o valor da aba Configurações.${current ? ` Hoje vale ${current.effective_answer_deadline_seconds} s.` : ""}`}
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

export default function AssistantsAdminPanel({ canManage, canAct = false }: { canManage: boolean; canAct?: boolean }) {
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
    const [editing, setEditing] = useState<AssistantAdminItem | "new" | null>(null);
    const [releasesOf, setReleasesOf] = useState<AssistantAdminItem | null>(null);
    const [testingDraft, setTestingDraft] = useState<AssistantAdminItem | null>(null);
    const [busyId, setBusyId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const [selectedFolder, setSelectedFolder] = useState<number | null>(null);
    const [folderEditor, setFolderEditor] = useState<
        { mode: "create" | "rename"; id: number | null; name: string; parentId: number | null } | null
    >(null);
    const [folderBusy, setFolderBusy] = useState(false);

    const roleNames = new Map((roles.data ?? []).map((role) => [role.id, role.name]));
    const sourceNames = new Map((sources.data ?? []).map((source) => [source.id, source.name]));
    const providerNames = new Map((providers.data ?? []).map((provider) => [provider.id, provider.name]));
    const aiDeviceNames = new Map((aiDevices.data ?? []).map((device) => [device.agent_id, device.name]));
    const allAssistants = assistants.data ?? [];
    const folderList = folders.data ?? [];
    const folderIds = new Set(folderList.map((folder) => folder.id));
    const currentFolder = selectedFolder !== null && folderIds.has(selectedFolder) ? selectedFolder : null;
    const list = currentFolder === null ? allAssistants : allAssistants.filter((item) => item.folder_id === currentFolder);
    const optionsReady = Boolean(roles.data && providers.data && sources.data && folders.data && aiDevices.data);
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

    const togglePublication = async (item: AssistantAdminItem) => {
        setBusyId(item.id);
        setActionError("");
        try {
            const updated = await baboonAssistantsApi.publishAssistant(item.id, !item.published);
            upsert(updated);
            notify({
                title: updated.published ? "Agente publicado" : "Agente despublicado",
                message: updated.published && updated.published_version ? `${updated.name} · v${updated.published_version}` : updated.name,
                tone: "success",
            });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível mudar a publicação."));
        } finally {
            setBusyId(null);
        }
    };

    // Já publicado e com rascunho mudado: publica de novo (nova versão).
    const publishDraft = async (item: AssistantAdminItem) => {
        setBusyId(item.id);
        setActionError("");
        try {
            const updated = await baboonAssistantsApi.publishAssistant(item.id, true);
            upsert(updated);
            notify({
                title: "Nova versão publicada",
                message: updated.published_version ? `${updated.name} · v${updated.published_version}` : updated.name,
                tone: "success",
            });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível publicar as mudanças."));
        } finally {
            setBusyId(null);
        }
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
        <section className="mcp-panel" aria-labelledby="assistant-admin-title">
            <PanelHeader
                titleId="assistant-admin-title"
                title="Agentes"
                description={canManage
                    ? "Crie, publique e defina quem pode usar cada agente."
                    : "Crie agentes e edite os seus. A publicação é feita por quem administra."}
                icon={<Bot size={18} strokeWidth={1.8} />}
                actions={(
                    <>
                        <Button variant="ghost" size="sm" busy={assistants.loading} loadingLabel="Atualizando" onClick={() => void reloadAll()}>
                            <RefreshCw size={15} aria-hidden="true" />Atualizar
                        </Button>
                        <Button variant="primary" size="sm" disabled={!optionsReady} onClick={() => setEditing("new")}>
                            <Plus size={15} aria-hidden="true" />
                            {currentFolder === null ? "Novo agente" : "Novo agente aqui"}
                        </Button>
                    </>
                )}
            />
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
            {!assistants.loading && !assistants.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Bot size={20} strokeWidth={1.8} />}
                    title={currentFolder === null ? "Nenhum agente" : "Nenhum agente nesta pasta"}
                    description={currentFolder === null
                        ? "Crie o primeiro agente com Novo agente."
                        : "Crie um agente aqui ou mova um agente para esta pasta pelo botão Editar."}
                />
            ) : (
                <ul className="mcp-tool-list" aria-busy={assistants.loading}>
                    {list.map((item) => (
                        <li key={item.id} className="mcp-tool-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{item.name}</strong>
                                {item.description && <p>{item.description}</p>}
                                <p>
                                    {item.mode === "responder"
                                        ? `Quem responde: a própria fonte (${SOURCE_MODE_LABELS.responder})`
                                        : `Quem responde: a IA do Lion · Provedor: ${item.provider_id ? providerNames.get(item.provider_id) ?? `#${item.provider_id}` : "nenhum"}`}
                                    {` · Atualizado em ${formatAssistantDate(item.updated_at)}`}
                                </p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className="mcp-tool-row__roles">
                                    <Folder size={14} aria-hidden="true" />
                                    {formatFolderPath(folderPath(folderList, item.folder_id))}
                                </span>
                                <span className="mcp-tool-row__roles">
                                    <Database size={14} aria-hidden="true" />
                                    {item.source_ids.length
                                        ? item.source_ids.map((id) => sourceNames.get(id) ?? `Fonte #${id}`).join(", ")
                                        : "Nenhuma fonte"}
                                </span>
                                <span className="mcp-tool-row__roles">
                                    <ShieldCheck size={14} aria-hidden="true" />
                                    {item.role_ids.length
                                        ? item.role_ids.map((id) => roleNames.get(id) ?? `Perfil #${id}`).join(", ")
                                        : "Nenhum perfil"}
                                </span>
                                <span className="mcp-tool-row__roles">
                                    <Server size={14} aria-hidden="true" />
                                    {item.ai_device_ids.length
                                        ? item.ai_device_ids.map((id) => aiDeviceNames.get(id) ?? id).join(", ")
                                        : "Nenhuma máquina de IA"}
                                </span>
                            </div>
                            <div className="mcp-tool-row__actions">
                                <span className={`mcp-status mcp-status--${item.published ? "active" : "off"}`}>
                                    {item.published
                                        ? `Publicado${item.published_version ? ` · v${item.published_version}` : ""}`
                                        : "Não publicado"}
                                </span>
                                {item.draft_changed && (
                                    <span className="mcp-status mcp-status--warning">Rascunho com mudanças</span>
                                )}
                                {item.live_without_ai_devices && (
                                    <span className="mcp-status mcp-status--warning">Publicado sem máquina de IA</span>
                                )}
                                {item.can_act && (
                                    <span className="mcp-status mcp-status--warning">Pode agir</span>
                                )}
                                {item.can_edit && (
                                    <Button variant="secondary" size="sm" disabled={!optionsReady || busyId === item.id} onClick={() => setEditing(item)}>
                                        Editar
                                    </Button>
                                )}
                                {item.can_edit && (
                                    <Button variant="secondary" size="sm" disabled={busyId === item.id} onClick={() => setTestingDraft(item)}>
                                        <FlaskConical size={15} aria-hidden="true" />Testar rascunho
                                    </Button>
                                )}
                                {item.can_edit && (
                                    <Button variant="ghost" size="sm" disabled={busyId === item.id} onClick={() => setReleasesOf(item)}>
                                        <History size={15} aria-hidden="true" />Versões
                                    </Button>
                                )}
                                {canManage && (
                                    <>
                                        <Button
                                            variant="secondary"
                                            size="sm"
                                            busy={busyId === item.id}
                                            loadingLabel="Salvando"
                                            onClick={() => void togglePublication(item)}
                                        >
                                            {item.published ? "Despublicar" : `Publicar v${item.next_version}`}
                                        </Button>
                                        {item.published && item.draft_changed && (
                                            <Button
                                                variant="primary"
                                                size="sm"
                                                busy={busyId === item.id}
                                                loadingLabel="Publicando"
                                                onClick={() => void publishDraft(item)}
                                            >
                                                {`Publicar v${item.next_version}`}
                                            </Button>
                                        )}
                                        <Button variant="danger" size="sm" disabled={busyId === item.id} onClick={() => void remove(item)}>
                                            Excluir
                                        </Button>
                                    </>
                                )}
                            </div>
                        </li>
                    ))}
                </ul>
            )}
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

            {editing && roles.data && providers.data && sources.data && folders.data && aiDevices.data && (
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
                <AssistantDraftTestDialog assistant={testingDraft} onClose={() => setTestingDraft(null)} />
            )}
        </section>
    );
}
