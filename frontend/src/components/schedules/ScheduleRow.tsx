// ============================================================
// SAVANNAZ CORE - SCHEDULES - TABLE ROW
// ============================================================
//
// Representa visualmente uma única linha da tabela de
// Agendamentos.
//
// Responsabilidade:
// - apresentar os dados de um Schedule;
// - apresentar informação de intervalo;
// - apresentar status ativo/inativo;
// - encaminhar ações de editar, ativar/desativar e excluir.
//
// Todas as operações são recebidas através de callbacks.
//
// Este componente NÃO:
// - chama a API;
// - altera diretamente o Schedule;
// - controla polling;
// - possui regras de criação/edição;
// - calcula a próxima execução.
// ============================================================

import type {
    Schedule,
} from "../../types/schedules";

import {
    formatarData,
    formatarTipo,
} from "../../utils/scheduleFormatters";
import { Pencil, Power, Trash2 } from "lucide-react";
import { Button } from "../ui/Button";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface ScheduleRowProps {
    schedule: Schedule;
    canEdit: boolean;
    canDelete: boolean;

    onEdit: (
        id: number
    ) => void | Promise<void>;

    onToggleStatus: (
        id: number,
        ativo: boolean
    ) => void | Promise<void>;

    onDelete: (
        id: number
    ) => void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function ScheduleRow({
    schedule,
    canEdit,
    canDelete,
    onEdit,
    onToggleStatus,
    onDelete,
}: ScheduleRowProps) {

    const graceSeconds = Number.isFinite(schedule.misfire_grace_seconds)
        ? schedule.misfire_grace_seconds
        : 300;
    const graceLabel = graceSeconds >= 3600
        ? `${graceSeconds / 3600} h`
        : t("{n} min", { n: Math.round(graceSeconds / 60) });

    return (
        <tr>

            {/* ==================================================
                ROBÔ
                ================================================== */}

            <td>
                {schedule.robot_name}
            </td>


            {/* ==================================================
                AGENT
                ================================================== */}

            <td>

                <div>

                    <strong>
                        {schedule.agent_name}
                    </strong>

                    {schedule.agent_id && (

                        <div className="schedule-agent-id">
                            {schedule.agent_id}
                        </div>

                    )}

                </div>

            </td>


            {/* ==================================================
                TIPO
                ================================================== */}

            <td>
                {formatarTipo(
                    schedule.tipo
                )}
            </td>


            {/* ==================================================
                HORÁRIO
                ================================================== */}

            <td>

                {schedule.horario}

                {schedule.intervalo_ativo && (

                    <small className="schedule-interval-summary">
                        {schedule.intervalo_unidade ===
                        "minutes" ? Number(schedule.intervalo_valor) === 1 ? t("A cada {n} minuto até {fim}", { n: schedule.intervalo_valor, fim: schedule.horario_fim }) : t("A cada {n} minutos até {fim}", { n: schedule.intervalo_valor, fim: schedule.horario_fim })
                          : Number(schedule.intervalo_valor) === 1 ? t("A cada {n} hora até {fim}", { n: schedule.intervalo_valor, fim: schedule.horario_fim }) : t("A cada {n} horas até {fim}", { n: schedule.intervalo_valor, fim: schedule.horario_fim })}

                    </small>

                )}

            </td>


            {/* ==================================================
                PRÓXIMA EXECUÇÃO
                ================================================== */}

            <td>

                {schedule.proxima_execucao
                    ? formatarData(
                        schedule.proxima_execucao
                    )
                    : "-"
                }

            </td>


            {/* ==================================================
                STATUS
                ================================================== */}

            <td>

                <div className="schedule-status-cell">
                    <span className={`schedule-status-badge ${schedule.ativo ? "active" : "inactive"}`}>
                        <i aria-hidden="true" />
                        {schedule.ativo ? t("Ativo") : t("Inativo")}
                    </span>
                    <small>
                        {schedule.misfire_policy === "skip"
                            ? t("Ignora atraso > {graceLabel}", { graceLabel })
                            : t("Recupera 1 atraso > {graceLabel}", { graceLabel })}
                    </small>
                    {schedule.ultima_ocorrencia_perdida && (
                        <strong>{t("Ignorada em {data}", { data: formatarData(schedule.ultima_ocorrencia_perdida) })}</strong>
                    )}
                </div>

            </td>


            {/* ==================================================
                AÇÕES
                ================================================== */}

            <td className="schedule-actions">

                {canEdit && <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                        onEdit(
                            schedule.id
                        );
                    }}
                >
                    <Pencil size={14} strokeWidth={1.9} aria-hidden="true" />
                    {t("Editar")}
                </Button>}

                {canEdit && <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                        onToggleStatus(
                            schedule.id,
                            !schedule.ativo
                        );
                    }}
                >
                    <Power size={14} strokeWidth={1.9} aria-hidden="true" />
                    {schedule.ativo
                        ? t("Desativar")
                        : t("Ativar")
                    }
                </Button>}

                {canDelete && <Button
                    variant="danger"
                    size="sm"
                    onClick={() => {
                        onDelete(
                            schedule.id
                        );
                    }}
                >
                    <Trash2 size={14} strokeWidth={1.9} aria-hidden="true" />
                    {t("Excluir")}
                </Button>}

                {!canEdit && !canDelete && (
                    <span className="table-readonly-label">{t("Consulta")}</span>
                )}

            </td>

        </tr>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default ScheduleRow;
