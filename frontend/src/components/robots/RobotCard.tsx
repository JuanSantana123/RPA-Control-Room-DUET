// ============================================================
// SAVANNAZ CORE - ROBOTS - ROBOT CARD
// ============================================================
//
// Responsabilidade:
// - renderizar um Robot publicado;
// - apresentar nome, arquivo e versão;
// - apresentar o menu contextual do Robot;
// - permitir abrir/fechar o snapshot de Libraries;
// - disponibilizar visualmente as ações Nova versão e Executar.
//
// Este componente NÃO:
// - realiza download diretamente;
// - exclui Robots diretamente;
// - executa Robots diretamente;
// - cria AutomationProjects;
// - consulta Libraries;
// - contém chamadas HTTP.
//
// Todas as operações são recebidas por callbacks.
//
// Integrações:
// - RobotsGrid;
// - RobotLibrariesSnapshot;
// - tipos Robot e RobotLibraryDependency.
//
// IMPORTANTE:
// A estrutura e as ações correspondem ao card existente
// atualmente no Robots.tsx.
// ============================================================

import {
    ChevronDown,
    ChevronRight,
    CirclePlay,
    Code2,
    Download,
    History,
    MoreVertical,
    Package,
    Trash2,
} from "lucide-react";

import type {
    Robot,
    RobotLibraryDependency,
} from "../../types/robots";

import RobotLibrariesSnapshot from "./RobotLibrariesSnapshot";
import { Button } from "../ui/Button";
import { t } from "../../i18n/index.ts";


interface RobotCardProps {
    robot: Robot;
    canDelete: boolean;
    canCreateProject: boolean;
    canExecute: boolean;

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
}


function RobotCard({
    robot,
    canDelete,
    canCreateProject,
    canExecute,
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
}: RobotCardProps) {

    const libraries =
        robotLibraries[robot.id] || [];

    const librariesExpanded =
        expandedRobotLibraries === robot.id;

    const librariesLoading =
        loadingRobotLibraries === robot.id;


    return (
        <article className="robot-card">

            <div className="robot-card-top">
                <div className="robot-card-icon">
                    <Package
                        size={20}
                        strokeWidth={1.7}
                    />
                </div>


                {/* Botão que abre o menu contextual do Robot. */}
                <button
                    type="button"
                    className="robot-card-menu"
                    title={t("Opções do robô")}
                    aria-label={t("Opções do robô")}
                    aria-expanded={openRobotMenu === robot.id}
                    aria-controls={`robot-menu-${robot.id}`}
                    onClick={(event) => {
                        event.stopPropagation();

                        onSetOpenRobotMenu(
                            openRobotMenu === robot.id
                                ? null
                                : robot.id
                        );
                    }}
                >
                    <MoreVertical
                        size={17}
                        strokeWidth={1.8}
                        aria-hidden="true"
                    />
                </button>


                {/* Menu contextual do Robot. */}
                {openRobotMenu === robot.id && (
                    <div
                        id={`robot-menu-${robot.id}`}
                        className="robot-card-context-menu"
                        role="group"
                        aria-label={t("Opções de {name}", { name: robot.name })}
                    >

                        {/* Baixa o arquivo da versão atual. */}
                        <button
                            type="button"
                            onClick={(event) => {
                                event.stopPropagation();

                                onDownloadRobot(robot);
                            }}
                        >
                            <Download
                                size={15}
                                strokeWidth={1.8}
                            />

                            <span>
                                {t("Exportar versão atual")}
                            </span>
                        </button>


                        {/* Solicita a exclusão do Robot. */}
                        {canDelete && <button
                            type="button"
                            className="robot-card-context-danger"
                            onClick={(event) => {
                                event.stopPropagation();

                                // Preserva o comportamento atual:
                                // fecha o menu antes da confirmação.
                                onSetOpenRobotMenu(null);

                                onDeleteRobot(robot);
                            }}
                        >
                            <Trash2
                                size={15}
                                strokeWidth={1.8}
                            />

                            <span>{t("Excluir")}</span>
                        </button>}
                    </div>
                )}
            </div>


            <div className="robot-card-body">
                <h3>{robot.name}</h3>

                <p className="robot-filename">
                    {robot.filename}
                </p>

                <div className="robot-card-meta">
                    <span>{t("Versão")}</span>

                    <strong>
                        {robot.version}
                    </strong>
                </div>
            </div>


            {/* ====================================================
                BIBLIOTECAS DO RELEASE

                O clique abre/consulta o snapshot exato das
                Libraries utilizadas por esta versão do Robot.
            ==================================================== */}

            <button
                type="button"
                className="robot-card-libraries-button"
                onClick={() =>
                    onToggleLibraries(robot)
                }
            >
                <span>
                    {t("Bibliotecas")}
                </span>

                <strong>
                    {librariesLoading
                        ? "..."
                        : loadedRobotLibraries.has(robot.id)
                            ? libraries.length
                            : t("Ver")}
                </strong>

                {librariesExpanded ? (
                    <ChevronDown
                        size={15}
                        strokeWidth={1.8}
                    />
                ) : (
                    <ChevronRight
                        size={15}
                        strokeWidth={1.8}
                    />
                )}
            </button>


            {/* Snapshot das Libraries do Release. */}
            {librariesExpanded && (
                <RobotLibrariesSnapshot
                    libraries={libraries}
                    loading={librariesLoading}
                />
            )}


            <div className="robot-card-actions">

                <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => onOpenVersions(robot)}
                >
                    <History size={15} strokeWidth={1.9} />
                    {t("Versões")}
                </Button>

                {/* Cria uma nova versão editável a partir do Robot. */}
                {canCreateProject && <Button
                    size="sm"
                    onClick={() =>
                        onCreateNewVersion(robot)
                    }
                >
                    <Code2
                        size={15}
                        strokeWidth={1.9}
                    />

                    {t("Nova versão")}
                </Button>}


                {/* Executa o Robot no Agent selecionado. */}
                {canExecute && <Button
                    size="sm"
                    onClick={() =>
                        onExecuteRobot(robot)
                    }
                    disabled={!selectedExecutionAgent}
                    busy={executingRobotId === robot.id}
                    loadingLabel={t("Enviando robô para execução")}
                >
                    <CirclePlay
                        size={15}
                        strokeWidth={1.9}
                    />

                    {t("Executar")}
                </Button>}
            </div>
        </article>
    );
}


export default RobotCard;
