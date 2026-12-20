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
import { t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const POLL_MS = 4000;

const WAIT_OPTIONS: ReadonlyArray<readonly [PublishWait, () => string, () => string]> = [
    ["all", () => t("Esperar todas"), () => t("O agente só passa a responder quando todas as máquinas escolhidas estiverem prontas.")],
    ["any", () => t("Liberar nas prontas"), () => t("Começa a responder assim que pelo menos uma máquina fica pronta. As outras instalam por trás e entram sozinhas.")],
];

const STATUS: Record<AssistantDeviceStatus["status"], { label: string; tone: string }> = {
    pronta: { get label() { return t("Pronta"); }, tone: "active" },
    instalando: { get label() { return t("Instalando"); }, tone: "warning" },
    pendente: { get label() { return t("Pendente"); }, tone: "off" },
    falhou: { get label() { return t("Falhou"); }, tone: "revoked" },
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
            eyebrow={t("Publicar v{next_version}", { next_version: assistant.next_version })}
            title={assistant.name}
            description={total > 0 ? t("O Lion instala tudo nas máquinas de IA antes de o agente responder nelas.") : t("Quem conversa passa a usar esta versão.")}
            icon={<Send size={20} strokeWidth={1.8} />}
            submitLabel={t("Publicar v{next_version}", { next_version: assistant.next_version })}
            errorTitle={t("Agente não publicado")}
            onSubmit={() => onPublish(waitFor)}
            onClose={onClose}
        >
            {total > 0 && <fieldset className="assistant-editor__choice">
                <legend>{t("Quando começar a responder")}</legend>
                {WAIT_OPTIONS.map(([value, label, note]) => (
                    <label key={value} className="mcp-role-option">
                        <input
                            type="radio"
                            name="assistant-publish-wait"
                            checked={waitFor === value}
                            onChange={() => setWaitFor(value)}
                        />
                        <span>
                            {label()}
                            <small className="assistant-option-note">{note()}</small>
                        </span>
                    </label>
                ))}
            </fieldset>}
            <p className="assistant-option-note">
                {total > 0
                    ? `${total} ${total === 1 ? t("máquina escolhida") : t("máquinas escolhidas")}.`
                    : t("Este agente não usa máquina de IA: entra no ar na hora.")}
                {total > 0 && assistant.published && assistant.published_version
                    ? ` ${t("Enquanto isso, a v{published_version} continua respondendo.", { published_version: assistant.published_version })}`
                    : ""}
            </p>
        </AssistantFormDialog>
    );
}

function describe(status: AssistantDevicesStatus | null): string {
    if (!status) return t("Preparo das máquinas deste agente.");
    if (status.pending_version) {
        const rule = status.pending_mode === "any" ? t("a primeira máquina ficar pronta") : t("todas ficarem prontas");
        const live = status.live_version ? ` ${t("Até lá, a v{live_version} responde.", { live_version: status.live_version })}` : "";
        return t("A v{pending_version} entra no ar quando {rule}.{live}", { pending_version: status.pending_version, rule, live });
    }
    if (status.live_version) return t("Máquinas da v{live_version}. Mudar aqui não publica versão nova.", { live_version: status.live_version });
    return t("Este agente não está publicado.");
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
            if (!signal?.aborted) setLoadError(getApiErrorMessage(err, t("Não foi possível ler as máquinas.")));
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
        const added = await act("add", () => baboonAssistantsApi.addAssistantDevice(assistant.id, choice), t("Não foi possível adicionar a máquina."));
        if (added) setChoice("");
    };

    const devices = status?.devices ?? [];
    const inUse = Boolean(status?.live_version || status?.pending_version);
    const options = aiDevices.filter((device) => !devices.some((item) => item.agent_id === device.agent_id));

    return (
        <AssistantFormDialog
            wide
            idPrefix="assistant-devices"
            eyebrow={t("Máquinas de IA")}
            title={assistant.name}
            description={describe(status)}
            icon={<Server size={20} strokeWidth={1.8} />}
            busy={busy !== ""}
            onClose={onClose}
            footer={<Button variant="ghost" onClick={onClose} disabled={busy !== ""}>{t("Fechar")}</Button>}
        >
            {loadError && (
                <FeedbackBanner
                    tone="error"
                    title={t("Máquinas desatualizadas")}
                    message={loadError}
                    action={{ label: t("Tentar de novo"), onClick: () => void load() }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title={t("Máquina não alterada")} message={actionError} onDismiss={() => setActionError("")} />}
            {canManage && inUse && (
                <div className="assistant-devices__add">
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-devices-choice">{t("Adicionar máquina")}</label>
                        <PremiumSelect
                            id="assistant-devices-choice"
                            aria-label={t("Adicionar máquina")}
                            value={choice}
                            disabled={options.length === 0 || busy !== ""}
                            onChange={(event) => setChoice(event.target.value)}
                        >
                            <option value="">{options.length ? t("Escolha a máquina") : t("Todas as máquinas de IA já estão na lista")}</option>
                            {options.map((device) => (
                                <option key={device.agent_id} value={device.agent_id}>{device.name}</option>
                            ))}
                        </PremiumSelect>
                    </div>
                    <Button variant="primary" disabled={!choice || busy !== ""} busy={busy === "add"} loadingLabel={t("Adicionando")} onClick={() => void add()}>
                        {t("Adicionar")}
                    </Button>
                </div>
            )}
            {status && devices.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Server size={20} strokeWidth={1.8} />}
                    title={t("Nenhuma máquina")}
                    description={inUse ? t("Adicione uma máquina de IA para o agente responder.") : t("Publique o agente para preparar as máquinas.")}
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
                                        ? <p>{t("Não é mais máquina de IA. Tire da lista ou devolva a Função IA.")}</p>
                                        : !device.available && <p>{t("Desligada ou sem aceitar trabalho agora.")}</p>}
                                    {device.error && <p>{serverText(device.error)}</p>}
                                </div>
                                <div className="mcp-tool-row__meta">
                                    <span className={`mcp-status mcp-status--${state.tone}`}>{state.label}</span>
                                </div>
                                {canManage && confirming === device.agent_id && (
                                    <div className="mcp-tool-row__actions">
                                        <Button variant="ghost" size="sm" disabled={busy !== ""} onClick={() => setConfirming("")}>{t("Cancelar")}</Button>
                                        <Button
                                            variant="danger"
                                            size="sm"
                                            disabled={busy !== ""}
                                            busy={working}
                                            loadingLabel={t("Tirando")}
                                            onClick={() => void act(
                                                device.agent_id,
                                                () => baboonAssistantsApi.removeAssistantDevice(assistant.id, device.agent_id),
                                                t("Não foi possível tirar a máquina."),
                                            )}
                                        >
                                            {t("Confirmar: tirar")}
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
                                                loadingLabel={t("Pedindo")}
                                                aria-label={t("Tentar de novo: {name}", { name: device.name })}
                                                onClick={() => void act(
                                                    device.agent_id,
                                                    () => baboonAssistantsApi.retryAssistantDevice(assistant.id, device.agent_id),
                                                    t("Não foi possível tentar de novo."),
                                                )}
                                            >
                                                {t("Tentar de novo")}
                                            </Button>
                                        )}
                                        <Button
                                            variant="ghost"
                                            size="sm"
                                            disabled={busy !== ""}
                                            aria-label={t("Tirar {name}", { name: device.name })}
                                            onClick={() => setConfirming(device.agent_id)}
                                        >
                                            {t("Tirar")}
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
