import {
    CircleCheck,
    Fingerprint,
    Network,
    Plus,
    RadioTower,
    ServerCog,
} from "lucide-react";

import type { AgentCreateState } from "../../types/agents";
import { Button } from "../ui/Button";

interface AgentCreatePanelProps {
    creatingAgent: boolean;
    createState: AgentCreateState;
    onCreate: () => void | Promise<void>;
}

function AgentCreatePanel({
    creatingAgent,
    createState,
    onCreate,
}: AgentCreatePanelProps) {
    const identityReady = !["idle", "creating"].includes(createState.status);
    const installerReady = ["downloaded", "waiting", "connected"].includes(createState.status);
    const connected = createState.status === "connected";

    return (
        <section className="content-panel agent-create-panel">
            <div className="content-panel-header ui-panel-header">
                <div className="ui-panel-header__copy">
                    <h2>Novo dispositivo</h2>
                    <p>
                        Prepare um Cheetah que reconhecerá este Control Room automaticamente.
                    </p>
                </div>

                <div className="agent-create-panel__status ui-panel-header__actions">
                    <ServerCog size={18} strokeWidth={1.8} aria-hidden="true" />
                    <span>Vínculo automático</span>
                </div>
            </div>

            <form
                className="agent-form agent-form--automatic"
                onSubmit={(event) => {
                    event.preventDefault();
                    void onCreate();
                }}
            >
                <div className="agent-auto-config" aria-label="Configuração automática do dispositivo">
                    <div className="agent-auto-config__item">
                        <Fingerprint size={18} aria-hidden="true" />
                        <span>
                            <strong>Identidade exclusiva</strong>
                            <small>Gerada e reconhecida pelo Control Room.</small>
                        </span>
                    </div>
                    <div className="agent-auto-config__item">
                        <Network size={18} aria-hidden="true" />
                        <span>
                            <strong>Rede sem configuração</strong>
                            <small>O instalador seleciona uma porta livre.</small>
                        </span>
                    </div>
                    <div className="agent-auto-config__item">
                        <RadioTower size={18} aria-hidden="true" />
                        <span>
                            <strong>Sincronização contínua</strong>
                            <small>Device e Cheetah se atualizam por heartbeat.</small>
                        </span>
                    </div>
                </div>

                <Button
                    variant="primary"
                    className="agent-create-submit"
                    type="submit"
                    busy={creatingAgent}
                    loadingLabel="Preparando dispositivo"
                >
                    <Plus size={16} strokeWidth={2} />
                    Preparar novo dispositivo
                </Button>

                <div className="agent-create-panel__assurance">
                    <CircleCheck size={15} aria-hidden="true" />
                    <span>O instalador será personalizado com um vínculo temporário e de uso único.</span>
                </div>

                <div className="agent-create-panel__progress" role="status" aria-live="polite">
                    <span className={identityReady ? "is-complete" : ""}>Criar identidade</span>
                    <span className={installerReady ? "is-complete" : ""}>Baixar instalador</span>
                    <span className={connected ? "is-complete" : ""}>Conectar Cheetah</span>
                </div>
            </form>
        </section>
    );
}

export default AgentCreatePanel;
