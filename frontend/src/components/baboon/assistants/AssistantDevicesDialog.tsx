// ============================================================
// SAVANNAZ BABOON - AGENTES - PUBLICAR E MÁQUINAS DE IA
// ============================================================
//
// - Publicar: escolhe entre esperar todas as máquinas ficarem
//   prontas ou liberar assim que a primeira ficar. Até lá, quem
//   conversa continua na versão que já estava no ar.
// - Máquinas: o preparo de cada uma na versão que está entrando
//   no ar (ou na publicada). Pôr e tirar máquina aqui não publica
//   versão nova.
//
// Sem diálogo dentro de diálogo: confirmações ficam na janela.
// ============================================================

import { Send, Server } from "lucide-react";
import { useState } from "react";

import { usePollingTask } from "../../../hooks/async/usePollingTask";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    AiDeviceOption,
    AssistantAdminItem,
    AssistantDeviceStatus,
    AssistantDevicesStatus,
    PublishWait,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import AssistantFormDialog from "./AssistantFormDialog";

const POLL_MS = 4000;

const WAIT_OPTIONS: ReadonlyArray<readonly [PublishWait, string, string]> = [
    ["all", "Esperar todas", "O agente só passa a responder quando todas as máquinas escolhidas estiverem prontas."],
    ["any", "Liberar nas prontas", "Começa a responder assim que pelo menos uma máquina fica pronta. As outras instalam por trás e entram sozinhas."],
];

const STATUS: Record<AssistantDeviceStatus["status"], { label: string; tone: string }> = {
    pronta: { label: "Pronta", tone: "active" },
    instalando: { label: "Instalando", tone: "warning" },
    pendente: { label: "Pendente", tone: "off" },
    falhou: { label: "Falhou", tone: "revoked" },
};

export function AssistantPublishDialog({
    assistant,
    onPublish,
    onClose,
}: {
    assistant: AssistantAdminItem;
    onPublish: (waitFor: PublishWait) => Promise<void>;
    onClose: () => void;
}) {
    const [waitFor, setWaitFor] = useState<PublishWait>("all");
    const total = assistant.ai_device_ids.length;

    return (
        <AssistantFormDialog
            idPrefix="assistant-publish"
            eyebrow={`Publicar v${assistant.next_version}`}
            title={assistant.name}
            description={total > 0 ? "O Lion instala tudo nas máquinas de IA antes de o agente responder nelas." : "Quem conversa passa a usar esta versão."}
            icon={<Send size={20} strokeWidth={1.8} />}
            submitLabel={`Publicar v${assistant.next_version}`}
            errorTitle="Agente não publicado"
            onSubmit={() => onPublish(waitFor)}
            onClose={onClose}
        >
            {total > 0 && <fieldset className="assistant-editor__choice">
                <legend>Quando começar a responder</legend>
                {WAIT_OPTIONS.map(([value, label, note]) => (
                    <label key={value} className="mcp-role-option">
                        <input
                            type="radio"
                            name="assistant-publish-wait"
                            checked={waitFor === value}
                            onChange={() => setWaitFor(value)}
                        />
                        <span>
                            {label}
                            <small className="assistant-option-note">{note}</small>
                        </span>
                    </label>
                ))}
            </fieldset>}
            <p className="assistant-option-note">
                {total > 0
                    ? `${total} ${total === 1 ? "máquina escolhida" : "máquinas escolhidas"}.`
                    : "Este agente não usa máquina de IA: entra no ar na hora."}
                {total > 0 && assistant.published && assistant.published_version
                    ? ` Enquanto isso, a v${assistant.published_version} continua respondendo.`
                    : ""}
            </p>
        </AssistantFormDialog>
    );
}

function describe(status: AssistantDevicesStatus | null): string {
    if (!status) return "Preparo das máquinas deste agente.";
    if (status.pending_version) {
        const rule = status.pending_mode === "any" ? "a primeira máquina ficar pronta" : "todas ficarem prontas";
        const live = status.live_version ? ` Até lá, a v${status.live_version} responde.` : "";
        return `A v${status.pending_version} entra no ar quando ${rule}.${live}`;
    }
    if (status.live_version) return `Máquinas da v${status.live_version}. Mudar aqui não publica versão nova.`;
    return "Este agente não está publicado.";
}

export function AssistantDevicesDialog({
    assistant,
    aiDevices,
    canManage,
    onChanged,
    onClose,
}: {
    assistant: AssistantAdminItem;
    aiDevices: AiDeviceOption[];
    canManage: boolean;
    // A lista do catálogo mudou no servidor: ler de novo.
    onChanged: () => void;
    onClose: () => void;
}) {
    const [status, setStatus] = useState<AssistantDevicesStatus | null>(null);
    const [loadError, setLoadError] = useState("");
    const [actionError, setActionError] = useState("");
    const [busy, setBusy] = useState("");
    const [confirming, setConfirming] = useState("");
    const [choice, setChoice] = useState("");

    const load = async (signal?: AbortSignal) => {
        try {
            const next = await baboonAssistantsApi.assistantDevices(assistant.id, signal);
            if (signal?.aborted) return;
            setStatus(next);
            setLoadError("");
            // Entrou no ar enquanto a janela estava aberta.
            if (status && status.live_version !== next.live_version) onChanged();
        } catch (err) {
            if (!signal?.aborted) setLoadError(getApiErrorMessage(err, "Não foi possível ler as máquinas."));
        }
    };
    // Parado durante uma ação: a resposta dela é a mais nova.
    usePollingTask(load, { enabled: !busy, intervalMs: POLL_MS });

    const act = async (key: string, run: () => Promise<AssistantDevicesStatus>, message: string) => {
        setBusy(key);
        setActionError("");
        try {
            setStatus(await run());
            setConfirming("");
            onChanged();
            return true;
        } catch (err) {
            setActionError(getApiErrorMessage(err, message));
            return false;
        } finally {
            setBusy("");
        }
    };

    const add = async () => {
        if (!choice) return;
        const added = await act("add", () => baboonAssistantsApi.addAssistantDevice(assistant.id, choice), "Não foi possível adicionar a máquina.");
        if (added) setChoice("");
    };

    const devices = status?.devices ?? [];
    const inUse = Boolean(status?.live_version || status?.pending_version);
    const options = aiDevices.filter((device) => !devices.some((item) => item.agent_id === device.agent_id));

    return (
        <AssistantFormDialog
            wide
            idPrefix="assistant-devices"
            eyebrow="Máquinas de IA"
            title={assistant.name}
            description={describe(status)}
            icon={<Server size={20} strokeWidth={1.8} />}
            busy={busy !== ""}
            onClose={onClose}
            footer={<Button variant="ghost" onClick={onClose} disabled={busy !== ""}>Fechar</Button>}
        >
            {loadError && (
                <FeedbackBanner
                    tone="error"
                    title="Máquinas desatualizadas"
                    message={loadError}
                    action={{ label: "Tentar de novo", onClick: () => void load() }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Máquina não alterada" message={actionError} onDismiss={() => setActionError("")} />}
            {canManage && inUse && (
                <div className="assistant-devices__add">
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-devices-choice">Adicionar máquina</label>
                        <PremiumSelect
                            id="assistant-devices-choice"
                            aria-label="Adicionar máquina"
                            value={choice}
                            disabled={options.length === 0 || busy !== ""}
                            onChange={(event) => setChoice(event.target.value)}
                        >
                            <option value="">{options.length ? "Escolha a máquina" : "Todas as máquinas de IA já estão na lista"}</option>
                            {options.map((device) => (
                                <option key={device.agent_id} value={device.agent_id}>{device.name}</option>
                            ))}
                        </PremiumSelect>
                    </div>
                    <Button variant="primary" disabled={!choice || busy !== ""} busy={busy === "add"} loadingLabel="Adicionando" onClick={() => void add()}>
                        Adicionar
                    </Button>
                </div>
            )}
            {status && devices.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Server size={20} strokeWidth={1.8} />}
                    title="Nenhuma máquina"
                    description={inUse ? "Adicione uma máquina de IA para o agente responder." : "Publique o agente para preparar as máquinas."}
                />
            ) : (
                <ul className="mcp-tool-list assistant-release-list assistant-devices" aria-busy={status === null && !loadError}>
                    {devices.map((device) => {
                        const state = STATUS[device.status];
                        const working = busy === device.agent_id;
                        const canRetry = device.status === "falhou" || device.status === "pendente";
                        return (
                            <li key={device.agent_id} className="mcp-tool-row">
                                <div className="mcp-tool-row__identity">
                                    <strong>{device.name}</strong>
                                    {!device.is_ai
                                        ? <p>Não é mais máquina de IA. Tire da lista ou devolva a Função IA.</p>
                                        : !device.available && <p>Desligada ou sem aceitar trabalho agora.</p>}
                                    {device.error && <p>{device.error}</p>}
                                </div>
                                <div className="mcp-tool-row__meta">
                                    <span className={`mcp-status mcp-status--${state.tone}`}>{state.label}</span>
                                </div>
                                {canManage && confirming === device.agent_id && (
                                    <div className="mcp-tool-row__actions">
                                        <Button variant="ghost" size="sm" disabled={busy !== ""} onClick={() => setConfirming("")}>Cancelar</Button>
                                        <Button
                                            variant="danger"
                                            size="sm"
                                            disabled={busy !== ""}
                                            busy={working}
                                            loadingLabel="Tirando"
                                            onClick={() => void act(
                                                device.agent_id,
                                                () => baboonAssistantsApi.removeAssistantDevice(assistant.id, device.agent_id),
                                                "Não foi possível tirar a máquina.",
                                            )}
                                        >
                                            Confirmar: tirar
                                        </Button>
                                    </div>
                                )}
                                {canManage && confirming !== device.agent_id && (
                                    <div className="mcp-tool-row__actions">
                                        {canRetry && (
                                            <Button
                                                variant="secondary"
                                                size="sm"
                                                disabled={busy !== ""}
                                                busy={working}
                                                loadingLabel="Pedindo"
                                                aria-label={`Tentar de novo: ${device.name}`}
                                                onClick={() => void act(
                                                    device.agent_id,
                                                    () => baboonAssistantsApi.retryAssistantDevice(assistant.id, device.agent_id),
                                                    "Não foi possível tentar de novo.",
                                                )}
                                            >
                                                Tentar de novo
                                            </Button>
                                        )}
                                        <Button
                                            variant="ghost"
                                            size="sm"
                                            disabled={busy !== ""}
                                            aria-label={`Tirar ${device.name}`}
                                            onClick={() => setConfirming(device.agent_id)}
                                        >
                                            Tirar
                                        </Button>
                                    </div>
                                )}
                            </li>
                        );
                    })}
                </ul>
            )}
        </AssistantFormDialog>
    );
}
