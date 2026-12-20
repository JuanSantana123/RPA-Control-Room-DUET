// ============================================================
// SAVANNAZ CORE - HISTORY - HEADER
// ============================================================
//
// Cabeçalho visual da página de histórico.
//
// Responsabilidade:
// - identificar a área de histórico;
// - apresentar título;
// - apresentar descrição.
//
// Este componente NÃO:
// - carrega execuções;
// - controla estado;
// - executa chamadas HTTP;
// - possui regras de histórico.
// ============================================================


import { RefreshCw } from "lucide-react";
import { Button } from "../ui/Button";
import PageHeader from "../ui/PageHeader";
import { t } from "../../i18n/index.ts";

// ============================================================
// COMPONENTE
// ============================================================

interface HistoryHeaderProps {
    refreshing?: boolean;
    onRefresh: () => void | Promise<void>;
}

function HistoryHeader({ refreshing = false, onRefresh }: HistoryHeaderProps) {

    return <PageHeader
        eyebrow={t("HISTÓRICO DE EXECUÇÕES")}
        title={t("Histórico")}
        description={t("Consulte as automações finalizadas e investigue seus resultados.")}
        actions={<Button
                onClick={onRefresh}
                busy={refreshing}
                loadingLabel={t("Atualizando histórico")}
            >
                <RefreshCw size={16} aria-hidden="true" />
                {t("Atualizar")}
            </Button>}
    />;
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default HistoryHeader;
