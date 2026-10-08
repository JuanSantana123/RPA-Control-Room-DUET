// ============================================================
// SAVANNAZ CORE - DASHBOARD - PLATFORM SUMMARY
// ============================================================
//
// Resumo geral da plataforma apresentado na área inferior
// do Dashboard.
//
// Responsabilidade:
// - apresentar Agents cadastrados;
// - apresentar Agents disponíveis;
// - apresentar robôs disponíveis.
//
// Este componente é exclusivamente visual.
//
// Ele NÃO:
// - executa chamadas HTTP;
// - mantém estado;
// - altera ou deriva dados operacionais.
// ============================================================

import type {
    DashboardStats,
} from "../../types/dashboard";
import { Boxes } from "lucide-react";
import PanelHeader from "../ui/PanelHeader";


// ============================================================
// PROPS
// ============================================================

interface DashboardPlatformSummaryProps {
    stats:
        DashboardStats | null;
}


// ============================================================
// COMPONENTE
// ============================================================

function DashboardPlatformSummary({
    stats,
}: DashboardPlatformSummaryProps) {

    return (
        <div className="dashboard-module">

            <PanelHeader
                icon={<Boxes />}
                title="Resumo da plataforma"
                description="Indicadores gerais do ambiente"
            />


            <div className="platform-summary">

                <div className="summary-item">

                    <span>
                        Dispositivos cadastrados
                    </span>

                    <strong>
                        {stats?.total_agents ?? 0}
                    </strong>

                </div>


                <div className="summary-item">

                    <span>
                        Dispositivos disponíveis
                    </span>

                    <strong>
                        {stats?.agents_online ?? 0}
                    </strong>

                </div>


                <div className="summary-item">

                    <span>
                        Robôs disponíveis
                    </span>

                    <strong>
                        {stats?.total_robots ?? 0}
                    </strong>

                </div>

            </div>

        </div>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default DashboardPlatformSummary;
