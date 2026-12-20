// ============================================================
// KANBAN CARD
// ============================================================
//
// Responsabilidade:
//     Renderiza um AutomationProject individual dentro de uma
//     coluna do Workflow / Kanban de Desenvolvimento.
//
// Este componente apresenta:
//     - título e ID da demanda;
//     - Checkout atual;
//     - responsáveis funcional e técnico;
//     - período planejado;
//     - esforço estimado;
//     - quantidade de comentários;
//     - estágio atual;
//     - ações de detalhes, Studio e publicação.
//
// Também participa do drag-and-drop do Kanban.
//
// Arquitetura:
//     O componente recebe projeto, estágio, permissões e ações
//     através de props.
//
// Este arquivo NÃO deve:
//     - realizar chamadas HTTP;
//     - carregar o Workflow;
//     - alterar diretamente estados globais da página;
//     - conhecer endpoints do backend;
//     - controlar outras colunas do Kanban.
//
// As regras de movimentação, abertura e publicação continuam
// sendo orquestradas por Development.tsx nesta etapa.
//
// Objetivo:
//     Retirar a representação visual de cada card do arquivo
//     principal e permitir reutilização e manutenção isoladas.
// ============================================================

import { stageName } from "../../../utils/stageName.ts";
import type {
    DragEvent,
} from "react";


import type {
    DevelopmentProject,
    DevelopmentStage,
} from "../../../types/development";


import {
    formatCardDate,
    parseApiDateTime,
} from "../../../utils/dateTime";
import { ArrowRight, Clock3, Code2, LockKeyhole, MessageSquare, MoveRight, PanelRightOpen, PackageCheck } from "lucide-react";
import { Button } from "../../ui/Button";
import { intlLocale } from "../../../i18n/index.ts";
import { t } from "../../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface KanbanCardProps {

    // Projeto representado pelo card.
    project: DevelopmentProject;

    // Estágio em que o projeto se encontra.
    stage: DevelopmentStage;

    stages: DevelopmentStage[];


    // ========================================================
    // ESTADO DO DRAG-AND-DROP
    // ========================================================

    // Projeto atualmente sendo persistido em outro estágio.
    movingProjectId: number | null;

    // Projeto atualmente sendo arrastado.
    draggedProjectId: number | null;


    // ========================================================
    // PERMISSÕES / ESTADO DE PUBLICAÇÃO
    // ========================================================

    canMoveDevelopmentStage: boolean;

    canPublishDevelopment: boolean;

    // null:
    //     nenhuma publicação em andamento.
    publishingProjectId: number | null;


    // ========================================================
    // DRAG-AND-DROP
    // ========================================================

    onDragStart: (
        event: DragEvent<HTMLElement>,
        project: DevelopmentProject,
        stage: DevelopmentStage
    ) => void;

    onDragEnd:
        () => void;

    onMove: (
        project: DevelopmentProject,
        targetStage: DevelopmentStage
    ) => void | Promise<void>;


    // ========================================================
    // AÇÕES
    // ========================================================

    onOpenDetails:
        (project: DevelopmentProject) => void;

    onOpenStudio:
        (project: DevelopmentProject) => void;

    onPublish:
        (project: DevelopmentProject) => void;
}


// ============================================================
// COMPONENTE
// ============================================================

function KanbanCard({
    project,
    stage,
    stages,

    movingProjectId,
    draggedProjectId,

    canMoveDevelopmentStage,
    canPublishDevelopment,

    publishingProjectId,

    onDragStart,
    onDragEnd,
    onMove,

    onOpenDetails,
    onOpenStudio,
    onPublish,
}: KanbanCardProps) {

    // ========================================================
    // ESTADOS VISUAIS DO CARD
    // ========================================================

    const moving =
        movingProjectId ===
        project.id;


    const dragging =
        draggedProjectId ===
        project.id;


    // Projetos da coluna PUBLISHED são somente leitura e
    // não participam do drag-and-drop.
    const publishedStage =
        stage.code ===
        "PUBLISHED";


    const draggable =
        canMoveDevelopmentStage &&
        !publishedStage &&
        movingProjectId === null;


    // ========================================================
    // INTERFACE
    // ========================================================

    return (

        <article
            className="kanban-card"
            draggable={
                draggable
            }

            onDragStart={(
                event
            ) => {
                onDragStart(
                    event,
                    project,
                    stage
                );
            }}

            onDragEnd={
                onDragEnd
            }

            style={{
                padding: 12,

                border:
                    "1px solid var(--color-border)",

                borderRadius:
                    8,

                background:
                    "var(--color-surface-raised)",

                boxShadow:
                    dragging
                        ? "var(--shadow-md)"
                        : "var(--shadow-xs)",

                opacity:
                    moving
                        ? 0.55
                        : (
                            dragging
                                ? 0.72
                                : 1
                        ),

                cursor:
                    draggable
                        ? "grab"
                        : "default",

                boxSizing:
                    "border-box",
            }}
        >

            {/* =============================================
                TÍTULO
            ============================================= */}

            <div
                style={{
                    display: "flex",

                    alignItems:
                        "flex-start",

                    justifyContent:
                        "space-between",

                    gap: 8,
                }}
            >

                <h3
                    style={{
                        margin: 0,

                        minWidth: 0,

                        fontSize: 13,

                        lineHeight:
                            1.35,

                        overflowWrap:
                            "anywhere",
                    }}
                >
                    {project.name}
                </h3>


                <span
                    style={{
                        flexShrink: 0,

                        fontSize: 10,

                        opacity: 0.5,
                    }}
                >
                    #{project.id}
                </span>

            </div>


            {/* =============================================
                CHECKOUT ATUAL
            ============================================= */}

            {project.checkout && (

                <div
                    style={{
                        display:
                            "flex",

                        alignItems:
                            "center",

                        gap: 7,

                        marginTop:
                            9,

                        padding:
                            "7px 9px",

                        border:
                            "1px solid color-mix(in srgb, var(--color-warning) 28%, var(--color-border))",

                        borderRadius:
                            7,

                        background:
                            "var(--color-warning-soft)",

                        fontSize:
                            10,

                        lineHeight:
                            1.35,
                    }}

                    title={
                        project.checkout.checked_out_at
                            ? t("Checkout realizado em {checked_out_at}", { checked_out_at: parseApiDateTime(
                                    project.checkout.checked_out_at
                                )?.toLocaleString(
                                    intlLocale()
                                ) || "Data não disponível" })
                            : undefined
                    }
                >

                    {/* Cadeado simples para indicar edição exclusiva. */}
                    <span
                        aria-hidden="true"

                        style={{
                            flexShrink: 0,
                        }}
                    >
                        <LockKeyhole size={13} strokeWidth={1.8} aria-hidden="true" />
                    </span>


                    <div
                        style={{
                            minWidth: 0,
                        }}
                    >

                        <div
                            style={{
                                fontWeight:
                                    750,

                                overflow:
                                    "hidden",

                                textOverflow:
                                    "ellipsis",

                                whiteSpace:
                                    "nowrap",
                            }}
                        >
                            {t("Em edição por {user_name}", { user_name: project.checkout.user_name ||
                                `Usuário #${project.checkout.user_id}` })}
                        </div>


                        {project.checkout.checked_out_at && (

                            <div
                                style={{
                                    marginTop:
                                        1,

                                    opacity:
                                        0.62,
                                }}
                            >
                                {t("desde {checked_out_at}", { checked_out_at: parseApiDateTime(
                                    project.checkout.checked_out_at
                                )?.toLocaleString(
                                    intlLocale(),
                                    {
                                        day:
                                            "2-digit",

                                        month:
                                            "2-digit",

                                        hour:
                                            "2-digit",

                                        minute:
                                            "2-digit",
                                    }
                                ) || "Data não disponível" })}
                            </div>
                        )}

                    </div>

                </div>
            )}


            {/* =============================================
                RESUMO DO PLANEJAMENTO
            ============================================= */}

            {(
                project.functional_responsible_name ||
                project.technical_responsible_name ||
                project.start_date ||
                project.due_date ||
                project.effort_hours != null ||
                (project.comments_count || 0) > 0
            ) && (

                <div
                    style={{
                        marginTop:
                            9,

                        paddingTop:
                            9,

                        borderTop:
                            "1px solid var(--color-border)",

                        display:
                            "grid",

                        gap:
                            5,

                        fontSize:
                            10,

                        lineHeight:
                            1.35,
                    }}
                >

                    {/* =====================================
                        RESPONSÁVEIS
                    ===================================== */}

                    {(
                        project.functional_responsible_name ||
                        project.technical_responsible_name
                    ) && (

                        <div
                            style={{
                                display:
                                    "grid",

                                gridTemplateColumns:
                                    "1fr 1fr",

                                gap:
                                    8,
                            }}
                        >

                            <div
                                style={{
                                    minWidth:
                                        0,
                                }}
                            >

                                <span
                                    style={{
                                        opacity:
                                            0.52,

                                        fontWeight:
                                            700,
                                    }}
                                >
                                    {t("FUNC.")}
                                </span>{" "}

                                <strong>
                                    {project.functional_responsible_name ||
                                        "—"}
                                </strong>

                            </div>


                            <div
                                style={{
                                    minWidth:
                                        0,
                                }}
                            >

                                <span
                                    style={{
                                        opacity:
                                            0.52,

                                        fontWeight:
                                            700,
                                    }}
                                >
                                    {t("TÉC.")}
                                </span>{" "}

                                <strong>
                                    {project.technical_responsible_name ||
                                        "—"}
                                </strong>

                            </div>

                        </div>
                    )}


                    {/* =====================================
                        PRAZO / ESFORÇO / COMENTÁRIOS
                    ===================================== */}

                    <div
                        style={{
                            display:
                                "flex",

                            flexWrap:
                                "wrap",

                            alignItems:
                                "center",

                            gap:
                                "4px 9px",

                            opacity:
                                0.72,
                        }}
                    >

                        {(
                            project.start_date ||
                            project.due_date
                        ) && (

                            <span className="kanban-card-meta-item">
                                {formatCardDate(
                                    project.start_date
                                )}

                                <ArrowRight size={12} strokeWidth={1.8} aria-hidden="true" />

                                {formatCardDate(
                                    project.due_date
                                )}
                            </span>
                        )}


                        {project.effort_hours != null && (

                            <span className="kanban-card-meta-item">
                                <Clock3 size={12} strokeWidth={1.8} aria-hidden="true" />
                                {`${project.effort_hours}h`}
                            </span>
                        )}


                        <span className="kanban-card-meta-item">
                            <MessageSquare size={13} strokeWidth={1.8} aria-hidden="true" />
                            {project.comments_count || 0}
                        </span>

                    </div>

                </div>
            )}


            {/* =============================================
                ESTÁGIO
            ============================================= */}

            <div
                style={{
                    display:
                        "flex",

                    alignItems:
                        "center",

                    justifyContent:
                        "space-between",

                    gap:
                        8,

                    marginTop:
                        10,
                }}
            >

                <span
                    style={{
                        minWidth:
                            0,

                        padding:
                            "3px 7px",

                        borderRadius:
                            999,

                        background:
                            "var(--color-surface-subtle)",

                        fontSize:
                            10,

                        fontWeight:
                            700,

                        whiteSpace:
                            "nowrap",

                        overflow:
                            "hidden",

                        textOverflow:
                            "ellipsis",
                    }}
                >
                    {moving
                        ? t("Movendo...")
                        : stageName(stage.name)}
                </span>


                {publishedStage && (

                    <span
                        style={{
                            flexShrink:
                                0,

                            fontSize:
                                10,

                            fontWeight:
                                800,

                            opacity:
                                0.65,
                        }}
                    >
                        {t("BLOQUEADO")}
                    </span>
                )}

            </div>


            {/* =============================================
                AÇÕES
            ============================================= */}

            <div
                className="kanban-card-actions"
                style={{
                    display:
                        "flex",

                    alignItems:
                        "center",

                    gap:
                        7,

                    marginTop:
                        11,
                }}
            >

                {/* Detalhes do planejamento e comentários. */}
                <Button
                    variant="secondary"
                    size="sm"
                    className="kanban-card-action"

                    disabled={
                        moving
                    }

                    onClick={() => {
                        onOpenDetails(
                            project
                        );
                    }}

                >
                    <PanelRightOpen size={14} strokeWidth={1.9} aria-hidden="true" />
                    {t("Detalhes")}
                </Button>


                {/* Abre o workspace no SAVANNAZ Studio. */}
                <Button
                    variant="secondary"
                    size="sm"
                    className="kanban-card-action"

                    disabled={
                        moving
                    }

                    onClick={() => {
                        onOpenStudio(
                            project
                        );
                    }}

                >
                    <Code2 size={14} strokeWidth={1.9} aria-hidden="true" />
                    {t("Abrir Studio")}
                </Button>


                {/* Publicação somente a partir da etapa APPROVED. */}
                {stage.code ===
                    "APPROVED" &&
                    canPublishDevelopment && (

                    <Button
                        size="sm"
                        className="kanban-card-action"

                        disabled={
                            moving ||
                            publishingProjectId !==
                                null
                        }

                        onClick={() => {
                            onPublish(
                                project
                            );
                        }}

                    >
                        <PackageCheck size={14} strokeWidth={1.9} aria-hidden="true" />
                        {t("Publicar")}
                    </Button>
                )}

                {draggable && (
                    <details className="kanban-card-move">
                        <summary aria-label={t("Mover {name} para outra etapa", { name: project.name })}>
                            <MoveRight size={14} strokeWidth={1.9} aria-hidden="true" />
                            {t("Mover")}
                        </summary>
                        <div className="kanban-card-move__menu" role="menu" aria-label={t("Etapas disponíveis")}>
                            {stages
                                .filter((target) => target.id !== stage.id && target.code !== "PUBLISHED")
                                .map((target) => (
                                    <button
                                        key={target.id}
                                        type="button"
                                        role="menuitem"
                                        onClick={(event) => {
                                            event.currentTarget.closest("details")?.removeAttribute("open");
                                            void onMove(project, target);
                                        }}
                                    >
                                        {stageName(target.name)}
                                    </button>
                                ))}
                        </div>
                    </details>
                )}

            </div>

        </article>
    );
}


export default KanbanCard;
