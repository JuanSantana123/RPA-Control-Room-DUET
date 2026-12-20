import { Gauge, Monitor } from "lucide-react";

import type { DashboardDeviceStates, DashboardOverview } from "../../types/dashboard";
import { capacity, explainCapacity } from "../../utils/dashboardOverview";
import EmptyState from "../ui/EmptyState";
import InfoTip from "../ui/InfoTip";
import PanelHeader from "../ui/PanelHeader";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";

/** Estados exclusivos: cada dispositivo aparece em um só. */
const STATES: { key: keyof DashboardDeviceStates; label: string; hint: string; always?: boolean }[] = [
  { key: "available", get label() { return t("Disponíveis"); }, get hint() { return t("Conectados e livres para executar um robô"); }, always: true },
  { key: "busy", get label() { return t("Ocupados"); }, get hint() { return t("Executando ou reservados para uma execução"); }, always: true },
  { key: "maintenance", get label() { return t("Em manutenção"); }, get hint() { return t("Pausados por um operador"); }, always: true },
  { key: "stale", get label() { return t("Sem sinal recente"); }, get hint() { return t("Constam conectados, mas pararam de responder"); } },
  { key: "offline", get label() { return t("Desconectados"); }, get hint() { return t("Sem conexão com o Control Room"); }, always: true },
  { key: "ai_only", get label() { return t("Só para IA"); }, get hint() { return t("Não recebem robôs e ficam fora do percentual"); } },
];

const RADIUS = 42;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;
const GAP = 2.5;

export default function DashboardCapacity({ devices }: { devices: DashboardOverview["devices"] }) {
  const { states } = devices;
  const ready = capacity(states);
  const slices = STATES.filter(({ key }) => key !== "ai_only" && states[key] > 0);
  const gap = slices.length > 1 ? GAP : 0;
  const arc = (key: keyof DashboardDeviceStates) => (states[key] / ready.total) * CIRCUMFERENCE;

  return (
    <section className="dash-panel dash-capacity">
      <PanelHeader icon={<Gauge size={18} aria-hidden="true" />} title={t("Capacidade dos dispositivos")} description={t("Agora, um robô por dispositivo")}
        actions={<InfoTip subject={t("Capacidade dos dispositivos")} text={explainCapacity(states)} />} />
      {devices.total === 0 ? (
        <EmptyState fill icon={<Monitor size={22} aria-hidden="true" />} title={t("Nenhum dispositivo cadastrado")} description={t("Cadastre um dispositivo para executar automações.")} />
      ) : (
        <div className="dash-capacity__body">
          <div className="dash-donut">
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle className="dash-donut__track" cx="50" cy="50" r={RADIUS} />
              {slices.map(({ key }, index) => {
                const start = slices.slice(0, index).reduce((sum, slice) => sum + arc(slice.key), 0);
                const length = Math.max(1, arc(key) - gap);
                return (
                  <circle key={key} className={`dash-donut__slice dash-state--${key}`} cx="50" cy="50" r={RADIUS}
                    strokeDasharray={`${length} ${CIRCUMFERENCE - length}`} strokeDashoffset={-(start + gap / 2)} />
                );
              })}
            </svg>
            <p className="dash-donut__center">
              <strong>{ready.percent === null ? "—" : `${ready.percent}%`}</strong>
              <span>{t("disponível")}</span>
            </p>
          </div>
          <ul className="dash-states">
            {STATES.filter(({ key, always }) => always || states[key] > 0).map(({ key, label, hint }) => (
              <li key={key} className={`dash-state--${key}`} title={hint}>
                <span className="dash-swatch" aria-hidden="true" /><span>{label}<span className="sr-only">: {hint}.</span></span><strong>{states[key].toLocaleString(intlLocale())}</strong>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
