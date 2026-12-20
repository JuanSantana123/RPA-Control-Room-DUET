import { forwardRef } from "react";
import { Check, CircleAlert, Download, LoaderCircle, RadioTower, X } from "lucide-react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { AgentCreateState, AgentProvisioning } from "../../types/agents";
import { Button, IconButton } from "../ui/Button";
import { t } from "../../i18n/index.ts";

interface AgentProvisioningDialogContentProps {
    state: AgentCreateState;
    provisioning?: AgentProvisioning;
    onClose: () => void;
    onRetry: (agentId?: string) => void | Promise<void>;
    onCancel?: (agentId: string) => void | Promise<void>;
    onComplete: () => void;
}

interface AgentProvisioningDialogProps extends AgentProvisioningDialogContentProps {
    open: boolean;
}

const stageOrder = ["identity", "download", "connection"] as const;

function currentStep(state: AgentCreateState) {
    switch (state.status) {
        case "creating":
            return 0;
        case "building":
        case "downloaded":
        case "failed":
            return 1;
        default:
            return 2;
    }
}

function agentIdFrom(state: AgentCreateState) {
    return "agentId" in state ? state.agentId : undefined;
}

function statusCopy(state: AgentCreateState) {
    switch (state.status) {
        case "creating":
            return [t("Criando identidade segura"), t("O Control Room está reservando uma identidade exclusiva para este Cheetah.")];
        case "building":
            return [t("Preparando o instalador"), t("O vínculo temporário está sendo incorporado ao instalador personalizado.")];
        case "downloaded":
            return [t("Download iniciado"), t("Abra o instalador baixado e conclua a instalação do SAVANNAZ Cheetah.")];
        case "waiting":
            return [t("Aguardando o Cheetah"), t("Instale o arquivo baixado. Esta tela será atualizada automaticamente no primeiro heartbeat.")];
        case "connected":
            return [t("Cheetah conectado"), t("O dispositivo concluiu o vínculo e já está disponível na visão operacional.")];
        case "expired":
            return [t("Vínculo expirado"), t("Gere um novo instalador para renovar o vínculo temporário deste dispositivo.")];
        case "cancelled":
            return [t("Provisionamento cancelado"), t("A identidade pendente foi removida e o instalador anterior não pode mais ser usado.")];
        case "failed":
            return [t("Não foi possível continuar"), state.failure.message];
        default:
            return [t("Preparar novo dispositivo"), t("O processo seguro será acompanhado até o primeiro contato do Cheetah.")];
    }
}

export const AgentProvisioningDialogContent = forwardRef<HTMLDivElement, AgentProvisioningDialogContentProps>(
    function AgentProvisioningDialogContent({ state, provisioning, onClose, onRetry, onCancel, onComplete }, ref) {
        const [title, message] = statusCopy(state);
        const agentId = agentIdFrom(state) ?? provisioning?.agent_id;
        const activeStep = currentStep(state);
        const isBusy = state.status === "creating" || state.status === "building";
        const canRetry = Boolean(agentId) && ["waiting", "expired", "failed", "downloaded"].includes(state.status);
        const isConnected = state.status === "connected";
        const isCancelled = state.status === "cancelled";

        return (
            <div
                ref={ref}
                className="agent-provisioning-dialog ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby="agent-provisioning-title"
                aria-describedby="agent-provisioning-description"
                tabIndex={-1}
            >
                <header className="agent-provisioning-dialog__header ui-modal-header">
                    <div>
                        <span className="page-eyebrow">{t("Vínculo automático")}</span>
                        <h2 id="agent-provisioning-title">{title}</h2>
                        <p id="agent-provisioning-description">{message}</p>
                    </div>
                    <IconButton
                        className="agent-provisioning-dialog__close"
                        label={t("Continuar provisionamento em segundo plano")}
                        icon={<X size={18} aria-hidden="true" />}
                        onClick={onClose}
                    />
                </header>

                <div className="agent-provisioning-dialog__body">
                    <div className="agent-provisioning-dialog__state" aria-live="polite" aria-atomic="true">
                        <span className={`agent-provisioning-dialog__state-icon is-${state.status}`} aria-hidden="true">
                            {isConnected ? <Check size={22} /> : state.status === "failed" || state.status === "expired"
                                ? <CircleAlert size={22} />
                                : state.status === "waiting" || state.status === "downloaded"
                                    ? <RadioTower size={22} />
                                    : <LoaderCircle size={22} className={isBusy ? "is-spinning" : undefined} />}
                        </span>
                        <div>
                            <strong>{title}</strong>
                            <span>{message}</span>
                            {agentId && <code>{agentId}</code>}
                            {state.status === "failed" && state.failure.requestId && (
                                <small>{t("Referência: {requestId}", { requestId: state.failure.requestId })}</small>
                            )}
                        </div>
                    </div>

                    {!isCancelled && (
                        <ol className="agent-provisioning-steps" aria-label={t("Etapas do provisionamento")}>
                            {stageOrder.map((stage, index) => {
                                const labels = [t("Criar identidade"), t("Baixar instalador"), t("Conectar Cheetah")];
                                const complete = index < activeStep || isConnected;
                                const current = index === activeStep && !isConnected;
                                return (
                                    <li key={stage} className={complete ? "is-complete" : current ? "is-current" : ""}>
                                        <span>{complete ? <Check size={14} aria-hidden="true" /> : index + 1}</span>
                                        <strong>{labels[index]}</strong>
                                    </li>
                                );
                            })}
                        </ol>
                    )}

                    {state.status === "waiting" && (
                        <div className="agent-provisioning-dialog__guidance">
                            <Download size={18} aria-hidden="true" />
                            <p><strong>{t("Próximo passo:")}</strong> {t("execute o instalador que acabou de ser baixado. Não é preciso informar ambiente, endereço ou porta.")}</p>
                        </div>
                    )}
                </div>

                <footer className="agent-provisioning-dialog__footer ui-modal-footer">
                    {isConnected || isCancelled ? (
                        <Button variant="primary" data-autofocus onClick={onComplete}>{t("Concluir")}</Button>
                    ) : (
                        <>
                            <Button variant="ghost" onClick={onClose}>{t("Continuar em segundo plano")}</Button>
                            {agentId && onCancel && (
                                <Button variant="danger" onClick={() => void onCancel(agentId)}>{t("Cancelar vínculo")}</Button>
                            )}
                            {canRetry && (
                                <Button
                                    variant="primary"
                                    busy={state.status === "building"}
                                    loadingLabel={t("Gerando instalador")}
                                    onClick={() => void onRetry(agentId)}
                                >
                                    <Download size={16} aria-hidden="true" />
                                    {t("Baixar novamente")}
                                </Button>
                            )}
                        </>
                    )}
                </footer>
            </div>
        );
    },
);

export default function AgentProvisioningDialog(props: AgentProvisioningDialogProps) {
    const dialogRef = useDialogFocus<HTMLDivElement>({
        open: props.open,
        onClose: props.onClose,
        closeOnEscape: true,
    });

    if (!props.open) return null;

    return createPortal(
        <div
            className="agent-provisioning-backdrop ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget) props.onClose();
            }}
        >
            <AgentProvisioningDialogContent
                ref={dialogRef}
                state={props.state}
                provisioning={props.provisioning}
                onClose={props.onClose}
                onRetry={props.onRetry}
                onCancel={props.onCancel}
                onComplete={props.onComplete}
            />
        </div>,
        document.body,
    );
}
