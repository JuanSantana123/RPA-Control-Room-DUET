import type { Dispatch, FormEvent, SetStateAction } from "react";
import { createPortal } from "react-dom";
import { CalendarClock, Globe2, RotateCw, ShieldAlert, X } from "lucide-react";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import type { AgentOption, RobotOption } from "../../types/schedules";
import { Button, IconButton } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import PremiumSelect from "../ui/PremiumSelect";
import { PanelSkeleton } from "../ui/Skeletons";
import { Switch } from "../ui/Switch";
import { TextField } from "../ui/TextField";
import { t } from "../../i18n/index.ts";

const DIAS_SEMANA = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

function diasDaSemana() {
  const nomes = [t("Seg"), t("Ter"), t("Qua"), t("Qui"), t("Sex"), t("Sáb"), t("Dom")];
  return DIAS_SEMANA.map((value, index) => [value, nomes[index]] as const);
}

interface ScheduleModalProps {
  editandoId: number | null;
  robots: RobotOption[];
  agents: AgentOption[];
  timezone: string;
  robotId: string;
  setRobotId: Dispatch<SetStateAction<string>>;
  agentId: string;
  setAgentId: Dispatch<SetStateAction<string>>;
  tipo: string;
  dataInicio: string;
  setDataInicio: Dispatch<SetStateAction<string>>;
  horario: string;
  setHorario: Dispatch<SetStateAction<string>>;
  diasSemana: string[];
  intervaloAtivo: boolean;
  setIntervaloAtivo: Dispatch<SetStateAction<boolean>>;
  intervaloValor: number;
  setIntervaloValor: Dispatch<SetStateAction<number>>;
  intervaloUnidade: string;
  setIntervaloUnidade: Dispatch<SetStateAction<string>>;
  horarioFim: string;
  setHorarioFim: Dispatch<SetStateAction<string>>;
  misfirePolicy: "run_once" | "skip";
  setMisfirePolicy: Dispatch<SetStateAction<"run_once" | "skip">>;
  misfireGraceSeconds: number;
  setMisfireGraceSeconds: Dispatch<SetStateAction<number>>;
  salvando: boolean;
  loadingOptions: boolean;
  formError: string;
  onClose: () => void;
  onChangeType: (novoTipo: string) => void;
  onToggleWeekday: (dia: string) => void;
  onRetryOptions: () => void | Promise<unknown>;
  onSave: () => void | Promise<void>;
}

export default function ScheduleModal({
  editandoId, robots, agents, timezone, robotId, setRobotId, agentId, setAgentId, tipo,
  dataInicio, setDataInicio, horario, setHorario, diasSemana, intervaloAtivo,
  setIntervaloAtivo, intervaloValor, setIntervaloValor, intervaloUnidade,
  setIntervaloUnidade, horarioFim, setHorarioFim, salvando, loadingOptions,
  misfirePolicy, setMisfirePolicy, misfireGraceSeconds, setMisfireGraceSeconds,
  formError, onClose, onChangeType, onToggleWeekday, onRetryOptions, onSave,
}: ScheduleModalProps) {
  const dialogRef = useDialogFocus<HTMLDivElement>({ open: true, onClose, closeOnEscape: !salvando });
  const weeklyInvalid = tipo === "weekly" && diasSemana.length === 0;
  const intervalInvalid = tipo !== "once" && intervaloAtivo && (!intervaloValor || !horarioFim);
  const recoveryInvalid = misfireGraceSeconds < 30 || misfireGraceSeconds > 86400;
  const formInvalid = loadingOptions || !robotId || !dataInicio || !horario || weeklyInvalid || intervalInvalid || recoveryInvalid;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!formInvalid && !salvando) void onSave();
  };

  return createPortal(
    <div className="schedule-modal-overlay ui-modal-backdrop" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !salvando) onClose();
    }}>
      <div ref={dialogRef} className="schedule-modal ui-modal-surface" role="dialog" aria-modal="true"
        aria-labelledby="schedule-modal-title" aria-describedby="schedule-modal-description" tabIndex={-1}>
        <header className="schedule-modal-header ui-modal-header">
          <div className="schedule-modal-heading">
            <span className="schedule-modal-heading__icon" aria-hidden="true"><CalendarClock size={19} /></span>
            <div>
              <h2 id="schedule-modal-title">{editandoId === null ? t("Novo agendamento") : t("Editar agendamento")}</h2>
              <p id="schedule-modal-description">{t("Defina a automação, o destino e quando a execução deverá começar.")}</p>
            </div>
          </div>
          <IconButton label={t("Fechar agendamento")} icon={<X size={17} aria-hidden="true" />}
            disabled={salvando} onClick={onClose} />
        </header>

        <form className="schedule-modal-form" onSubmit={handleSubmit}>
          <div className="schedule-modal-body">
            {formError && <FeedbackBanner tone="error" title={t("Não foi possível concluir o agendamento")}
              message={formError} hint={loadingOptions ? undefined : t("Seu preenchimento foi preservado. Corrija o item indicado e tente novamente.")} />}

            {loadingOptions ? (
              <div className="schedule-modal-loading" aria-label={t("Carregando opções do agendamento")}><PanelSkeleton lines={5} /></div>
            ) : <>
              <section className="schedule-form-section" aria-labelledby="schedule-target-title">
                <div className="schedule-form-section__heading"><span>1</span><div>
                  <h3 id="schedule-target-title">{t("O que será executado")}</h3>
                  <p>{t("Escolha o robô e, opcionalmente, fixe um dispositivo.")}</p>
                </div></div>
                <div className="schedule-form-grid">
                  <div className="schedule-form-group">
                    <label htmlFor="schedule-robot">{t("Robô")}</label>
                    <PremiumSelect id="schedule-robot" value={robotId} onChange={(event) => setRobotId(event.target.value)} required>
                      <option value="">{t("Selecione um robô")}</option>
                      {robots.map((robot) => <option key={robot.id} value={robot.id}>{robot.name}</option>)}
                    </PremiumSelect>
                  </div>
                  <div className="schedule-form-group">
                    <label htmlFor="schedule-agent">{t("Dispositivo")}</label>
                    <PremiumSelect id="schedule-agent" value={agentId} onChange={(event) => setAgentId(event.target.value)}>
                      <option value="">{t("Seleção automática")}</option>
                      {agents.map((agent) => <option key={agent.agent_id} value={agent.agent_id}>{agent.name} · {agent.status}</option>)}
                    </PremiumSelect>
                    <small>{t("Automático usa um dispositivo disponível no momento da execução.")}</small>
                  </div>
                </div>
                {robots.length === 0 && <div className="schedule-options-empty" role="status">
                  <span>{t("Nenhum robô publicado está disponível.")}</span>
                  <Button size="sm" variant="ghost" type="button" onClick={() => void onRetryOptions()}>
                    <RotateCw size={14} aria-hidden="true" /> {t("Atualizar opções")}
                  </Button>
                </div>}
              </section>

              <section className="schedule-form-section" aria-labelledby="schedule-time-title">
                <div className="schedule-form-section__heading"><span>2</span><div>
                  <h3 id="schedule-time-title">{t("Quando deverá executar")}</h3>
                  <p>{t("Configure o início e a recorrência da automação.")}</p>
                </div></div>
                <div className="schedule-timezone-note" role="note">
                  <Globe2 size={16} aria-hidden="true" />
                  <div>
                    <strong>{t("Fuso horário do Control Room")}</strong>
                    <span>{t("{timezone} · horários inválidos ou ambíguos em mudanças de horário civil serão recusados.", { timezone })}</span>
                  </div>
                </div>
                <div className="schedule-form-grid schedule-form-grid--timing">
                  <div className="schedule-form-group">
                    <label htmlFor="schedule-type">{t("Frequência")}</label>
                    <PremiumSelect id="schedule-type" value={tipo} onChange={(event) => onChangeType(event.target.value)} required>
                      <option value="once">{t("Uma vez")}</option><option value="daily">{t("Diariamente")}</option>
                      <option value="weekly">{t("Semanalmente")}</option><option value="monthly">{t("Mensalmente")}</option>
                    </PremiumSelect>
                  </div>
                  <TextField id="schedule-start-date" label={t("Data de início")} type="date" value={dataInicio}
                    onChange={(event) => setDataInicio(event.target.value)} required />
                  <TextField id="schedule-time" label={t("Horário")} type="time" value={horario}
                    onChange={(event) => setHorario(event.target.value)} required />
                </div>

                {tipo === "weekly" && <fieldset className="schedule-weekdays-fieldset">
                  <legend>{t("Dias da semana")}</legend>
                  <div className="schedule-weekdays">{diasDaSemana().map(([value, label]) => <label key={value}>
                    <input type="checkbox" checked={diasSemana.includes(value)} onChange={() => onToggleWeekday(value)} />
                    <span>{label}</span>
                  </label>)}</div>
                  {weeklyInvalid && <small>{t("Selecione ao menos um dia.")}</small>}
                </fieldset>}

                {tipo !== "once" && <div className="schedule-interval-block">
                  <Switch label={t("Repetir dentro de uma janela")}
                    description={t("Cria novas execuções no intervalo informado até o horário limite.")}
                    checked={intervaloAtivo} onChange={(event) => setIntervaloAtivo(event.target.checked)} />
                  {intervaloAtivo && <div className="schedule-interval-config">
                    <TextField id="schedule-interval-value" label={t("Executar a cada")} type="number" min={1}
                      value={intervaloValor} onChange={(event) => setIntervaloValor(Number(event.target.value))} required />
                    <div className="schedule-form-group"><label htmlFor="schedule-interval-unit">{t("Unidade")}</label>
                      <PremiumSelect id="schedule-interval-unit" value={intervaloUnidade}
                        onChange={(event) => setIntervaloUnidade(event.target.value)}>
                        <option value="minutes">{t("Minutos")}</option><option value="hours">{t("Horas")}</option>
                      </PremiumSelect>
                    </div>
                    <TextField id="schedule-end-time" label={t("Repetir até")} type="time" value={horarioFim}
                      onChange={(event) => setHorarioFim(event.target.value)} required />
                  </div>}
                </div>}
              </section>

              <section className="schedule-form-section" aria-labelledby="schedule-recovery-title">
                <div className="schedule-form-section__heading"><span>3</span><div>
                  <h3 id="schedule-recovery-title">{t("Como recuperar atrasos")}</h3>
                  <p>{t("Defina o comportamento após reinício ou indisponibilidade do Control Room.")}</p>
                </div></div>
                <div className="schedule-misfire-note" role="note">
                  <ShieldAlert size={17} aria-hidden="true" />
                  <span>{t("A tolerância absorve pequenos atrasos de polling. Depois dela, a política escolhida decide o destino da ocorrência.")}</span>
                </div>
                <div className="schedule-form-grid schedule-form-grid--recovery">
                  <div className="schedule-form-group">
                    <label htmlFor="schedule-misfire-policy">{t("Ocorrência vencida")}</label>
                    <PremiumSelect id="schedule-misfire-policy" value={misfirePolicy}
                      onChange={(event) => setMisfirePolicy(event.target.value === "skip" ? "skip" : "run_once")}>
                      <option value="run_once">{t("Executar uma vez ao retornar")}</option>
                      <option value="skip">{t("Ignorar e seguir a agenda")}</option>
                    </PremiumSelect>
                    <small>{misfirePolicy === "skip"
                      ? t("A ocorrência antiga não gera execução; a próxima data válida é preservada.")
                      : t("Cria somente uma execução de recuperação, mesmo após várias ocorrências perdidas.")}</small>
                  </div>
                  <div className="schedule-form-group">
                    <label htmlFor="schedule-misfire-grace">{t("Tolerância")}</label>
                    <PremiumSelect id="schedule-misfire-grace" value={String(misfireGraceSeconds)}
                      onChange={(event) => setMisfireGraceSeconds(Number(event.target.value))}>
                      <option value="60">{t("1 minuto")}</option>
                      <option value="300">{t("5 minutos")}</option>
                      <option value="600">{t("10 minutos")}</option>
                      <option value="1800">{t("30 minutos")}</option>
                      <option value="3600">{t("1 hora")}</option>
                      <option value="21600">{t("6 horas")}</option>
                      <option value="86400">{t("24 horas")}</option>
                    </PremiumSelect>
                    <small>{t("Margem antes de considerar uma ocorrência perdida.")}</small>
                  </div>
                </div>
              </section>
            </>}
          </div>

          <footer className="schedule-modal-actions ui-modal-footer">
            <p aria-live="polite">{formInvalid ? t("Preencha os campos obrigatórios para salvar.") : t("Configuração pronta para ser salva.")}</p>
            <div>
              <Button variant="secondary" type="button" onClick={onClose} disabled={salvando}>{t("Cancelar")}</Button>
              <Button variant="primary" type="submit" busy={salvando} disabled={formInvalid} loadingLabel={t("Salvando agendamento")}>
                {editandoId === null ? t("Criar agendamento") : t("Salvar alterações")}
              </Button>
            </div>
          </footer>
        </form>
      </div>
    </div>,
    document.body,
  );
}
