// ============================================================
// SAVANNAZ CORE - ROBOTS - ROBOTS GRID
// ============================================================
//
// Responsabilidade:
// - renderizar a coleção de Robots da localização selecionada;
// - controlar somente os estados visuais de carregamento,
//   lista vazia e grid;
// - delegar cada Robot individual ao RobotCard.
//
// Este componente NÃO:
// - busca Robots;
// - altera pastas;
// - executa chamadas HTTP;
// - controla regras de Libraries;
// - executa automações.
//
// Dados e operações chegam por propriedades.
//
// Integrações:
// - RobotCard;
// - tipos Robot e RobotLibraryDependency;
// - página Robots / futuros hooks da área.
// ============================================================

import { Package } from "lucide-react";

import type {
    Robot,
    RobotLibraryDependency,
} from "../../types/robots";

import RobotCard from "./RobotCard";
import { CardGridSkeleton } from "../ui/Skeletons";
import { Button } from "../ui/Button";
import EmptyState from "../ui/EmptyState";
import { t } from "../../i18n/index.ts";


interface RobotsGridProps {
    robots: Robot[];
    canCreate: boolean;
    canDelete: boolean;
    canCreateProject: boolean;
    canExecute: boolean;
    totalRobotCount: number;
    viewMode: "grid" | "list";
    hasActiveFilter: boolean;
    loadingRobots: boolean;

    openRobotMenu: number | null;
    expandedRobotLibraries: number | null;
    loadingRobotLibraries: number | null;

    robotLibraries: Record<
        number,
        RobotLibraryDependency[]
    >;

    loadedRobotLibraries: Set<number>;

    selectedExecutionAgent: string;
    executingRobotId: number | null;

    onSetOpenRobotMenu: (
        robotId: number | null
    ) => void;

    onDownloadRobot: (
        robot: Robot
    ) => void;

    onDeleteRobot: (
        robot: Robot
    ) => void;

    onToggleLibraries: (
        robot: Robot
    ) => void;

    onCreateNewVersion: (
        robot: Robot
    ) => void;

    onOpenVersions: (
        robot: Robot
    ) => void;

    onExecuteRobot: (
        robot: Robot
    ) => void;

    onClearFilter: () => void;
}


function RobotsGrid({
    robots,
    canCreate,
    canDelete,
    canCreateProject,
    canExecute,
    totalRobotCount,
    viewMode,
    hasActiveFilter,
    loadingRobots,
    openRobotMenu,
    expandedRobotLibraries,
    loadingRobotLibraries,
    robotLibraries,
    loadedRobotLibraries,
    selectedExecutionAgent,
    executingRobotId,
    onSetOpenRobotMenu,
    onDownloadRobot,
    onDeleteRobot,
    onToggleLibraries,
    onCreateNewVersion,
    onOpenVersions,
    onExecuteRobot,
    onClearFilter,
}: RobotsGridProps) {

    return (
        <div className="selected-robots-content">

            {loadingRobots ? (
                <CardGridSkeleton count={3} />
            ) : robots.length === 0 ? (
                <EmptyState
                    icon={<Package />}
                    title={hasActiveFilter && totalRobotCount > 0 ? t("Nenhum resultado encontrado") : t("Nenhum robô nesta pasta")}
                    description={hasActiveFilter && totalRobotCount > 0
                        ? t("Ajuste o termo de pesquisa ou a ordenação para localizar outra automação.")
                        : canCreate
                            ? t("Envie um pacote para disponibilizar uma automação nesta localização.")
                            : t("Nenhuma automação está disponível para consulta nesta localização.")}
                    action={hasActiveFilter && totalRobotCount > 0 ? (
                        <Button size="sm" onClick={onClearFilter}>{t("Limpar pesquisa")}</Button>
                    ) : undefined}
                />
            ) : (
                <div className={`robots-grid robots-grid--${viewMode}`}>

                    {robots.map((robot) => (
                        <RobotCard
                            canDelete={canDelete}
                            canCreateProject={canCreateProject}
                            canExecute={canExecute}
                            key={robot.id}
                            robot={robot}
                            openRobotMenu={openRobotMenu}
                            expandedRobotLibraries={
                                expandedRobotLibraries
                            }
                            loadingRobotLibraries={
                                loadingRobotLibraries
                            }
                            robotLibraries={robotLibraries}
                            loadedRobotLibraries={
                                loadedRobotLibraries
                            }
                            selectedExecutionAgent={
                                selectedExecutionAgent
                            }
                            executingRobotId={
                                executingRobotId
                            }
                            onSetOpenRobotMenu={
                                onSetOpenRobotMenu
                            }
                            onDownloadRobot={
                                onDownloadRobot
                            }
                            onDeleteRobot={
                                onDeleteRobot
                            }
                            onToggleLibraries={
                                onToggleLibraries
                            }
                            onCreateNewVersion={
                                onCreateNewVersion
                            }
                            onOpenVersions={onOpenVersions}
                            onExecuteRobot={
                                onExecuteRobot
                            }
                        />
                    ))}
                </div>
            )}
        </div>
    );
}


export default RobotsGrid;
