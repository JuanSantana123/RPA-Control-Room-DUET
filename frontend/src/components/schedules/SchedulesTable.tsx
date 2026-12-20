// ============================================================
// SAVANNAZ CORE - SCHEDULES - TABLE
// ============================================================
//
// Tabela visual da área de Agendamentos.
//
// Responsabilidade:
// - renderizar o painel da listagem;
// - renderizar cabeçalhos da tabela;
// - apresentar estado de carregamento;
// - apresentar estado de lista vazia;
// - delegar cada Schedule para ScheduleRow.
//
// As ações operacionais são recebidas por callbacks e
// encaminhadas para cada linha.
//
// Este componente NÃO:
// - carrega dados;
// - executa polling;
// - chama endpoints;
// - cria ou edita agendamentos;
// - mantém estado do Scheduler.
// ============================================================

import ScheduleRow from "./ScheduleRow";

import { TableSkeleton }
    from "../ui/Skeletons";
import EmptyState from "../ui/EmptyState";
import { CalendarClock } from "lucide-react";
import AccessModeBadge from "../ui/AccessModeBadge";
import { useMemo, useState } from "react";
import SearchField from "../ui/SearchField";
import PremiumSelect from "../ui/PremiumSelect";
import { Button } from "../ui/Button";
import PanelHeader from "../ui/PanelHeader";

import type {
    Schedule,
} from "../../types/schedules";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface SchedulesTableProps {
    schedules: Schedule[];
    loading: boolean;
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

function SchedulesTable({
    schedules,
    loading,
    canEdit,
    canDelete,
    onEdit,
    onToggleStatus,
    onDelete,
}: SchedulesTableProps) {

    const [search, setSearch] = useState("");
    const [status, setStatus] = useState<"all" | "active" | "inactive">("all");
    const filteredSchedules = useMemo(() => {
        const term = search.trim().toLocaleLowerCase("pt-BR");

        return schedules.filter((schedule) => {
            const matchesStatus = status === "all"
                || (status === "active" ? schedule.ativo : !schedule.ativo);
            const matchesSearch = !term || [
                String(schedule.id),
                schedule.robot_name,
                schedule.agent_name,
                schedule.agent_id ?? "",
                schedule.tipo,
            ].some((value) => value.toLocaleLowerCase("pt-BR").includes(term));

            return matchesStatus && matchesSearch;
        });
    }, [schedules, search, status]);
    const hasFilters = Boolean(search.trim()) || status !== "all";
    const clearFilters = () => {
        setSearch("");
        setStatus("all");
    };

    return (
        <section className="content-panel schedules-panel">

            <PanelHeader
                icon={<CalendarClock />}
                title={t("Agendamentos cadastrados")}
                description={t("Gerencie as execuções automáticas dos robôs.")}
                actions={(
                    <div className="schedules-panel-meta">
                        {!canEdit && !canDelete && <AccessModeBadge />}
                        <span className="schedules-result-count">
                            {hasFilters ? `${filteredSchedules.length}/${schedules.length}` : schedules.length}
                        </span>
                    </div>
                )}
            />

            {schedules.length > 0 && (
                <div className="schedules-filterbar" aria-label={t("Filtros dos agendamentos")}>
                    <SearchField
                        label={t("Pesquisar agendamentos")}
                        value={search}
                        placeholder={t("Pesquisar por robô, Device, tipo ou ID...")}
                        onValueChange={setSearch}
                    />
                    <PremiumSelect
                        value={status}
                        aria-label={t("Filtrar agendamentos por situação")}
                        onChange={(event) => setStatus(event.target.value as "all" | "active" | "inactive")}
                    >
                        <option value="all">{t("Todas as situações")}</option>
                        <option value="active">{t("Ativos")}</option>
                        <option value="inactive">{t("Inativos")}</option>
                    </PremiumSelect>
                    <Button size="sm" variant="ghost" disabled={!hasFilters} onClick={clearFilters}>
                        {t("Limpar filtros")}
                    </Button>
                </div>
            )}


            <div className="schedules-table-wrapper">

                <table className="schedules-table">

                    <thead>

                        <tr>
                            <th>{t("Robô")}</th>
                            <th>{t("Dispositivo")}</th>
                            <th>{t("Tipo")}</th>
                            <th>{t("Horário")}</th>
                            <th>{t("Próxima execução")}</th>
                            <th>{t("Situação")}</th>
                            <th>{t("Ações")}</th>
                        </tr>

                    </thead>


                    <tbody>

                        {/* ==========================================
                            CARREGAMENTO
                            ========================================== */}

                        {loading && (

                            <tr>
                                <td
                                    colSpan={7}
                                    className="table-loading-state"
                                >
                                    <TableSkeleton rows={4} columns={5} />
                                </td>
                            </tr>

                        )}


                        {/* ==========================================
                            LISTA VAZIA
                            ========================================== */}

                        {!loading &&
                            schedules.length === 0 && (

                                <tr>
                                    <td colSpan={7}>
                                        <EmptyState
                                            icon={<CalendarClock />}
                                            title={t("Nenhum agendamento cadastrado")}
                                            description={t("Crie um agendamento para executar robôs automaticamente em datas e horários definidos.")}
                                        />
                                    </td>
                                </tr>

                            )}

                        {!loading && schedules.length > 0 && filteredSchedules.length === 0 && (
                            <tr>
                                <td colSpan={7}>
                                    <EmptyState
                                        icon={<CalendarClock />}
                                        title={t("Nenhum agendamento corresponde aos filtros")}
                                        description={t("Ajuste a pesquisa ou a situação para localizar outros agendamentos.")}
                                        action={<Button size="sm" onClick={clearFilters}>{t("Limpar filtros")}</Button>}
                                    />
                                </td>
                            </tr>
                        )}


                        {/* ==========================================
                            AGENDAMENTOS
                            ========================================== */}

                        {!loading &&
                            filteredSchedules.map(
                                (schedule) => (

                                    <ScheduleRow
                                        key={schedule.id}
                                        schedule={schedule}
                                        canEdit={canEdit}
                                        canDelete={canDelete}
                                        onEdit={onEdit}
                                        onToggleStatus={
                                            onToggleStatus
                                        }
                                        onDelete={onDelete}
                                    />

                                )
                            )}

                    </tbody>

                </table>

            </div>

        </section>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default SchedulesTable;
