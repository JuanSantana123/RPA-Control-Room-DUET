import { useState, type KeyboardEvent } from "react";
import { ChartColumn } from "lucide-react";

import type { DashboardHistory, DashboardOutcomes } from "../../types/dashboard";
import { axisTicks, axisTop, bucketLabel, bucketTitle, dayMarks, explainSuccessRate, labelStep, periodLabel, successRate } from "../../utils/dashboardOverview";
import EmptyState from "../ui/EmptyState";
import InfoTip from "../ui/InfoTip";
import PanelHeader from "../ui/PanelHeader";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";

type Series = keyof DashboardOutcomes;

/** Da base para o topo. O cinza separa o verde do vermelho para quem não os distingue. */
const SERIES: { key: Series; label: string }[] = [
  { key: "success", get label() { return t("Sucesso"); } },
  { key: "cancelled", get label() { return t("Canceladas ou paradas"); } },
  { key: "unknown", get label() { return t("Sem resultado confirmado"); } },
  { key: "error", get label() { return t("Falha"); } },
];

interface DashboardExecutionsChartProps {
  history: DashboardHistory;
  /** Momento da leitura no servidor: fim real do último intervalo. */
  until: string;
  /** Outro período foi pedido e a resposta ainda não chegou. */
  outdated: boolean;
}

export default function DashboardExecutionsChart({ history, until, outdated }: DashboardExecutionsChartProps) {
  const [hidden, setHidden] = useState<Series[]>([]);
  const [active, setActive] = useState<number | null>(null);
  const { buckets, totals, unit } = history;

  // "Sem resultado confirmado" é raro: só aparece quando existe.
  const series = SERIES.filter(({ key }) => key !== "unknown" || totals.unknown > 0);
  const shown = series.filter(({ key }) => !hidden.includes(key));
  const visible = shown.length > 0 ? shown : series;
  const finished = totals.success + totals.error + totals.cancelled + totals.unknown;
  const rate = successRate(totals);
  const top = axisTop(Math.max(0, ...buckets.map((bucket) => visible.reduce((sum, { key }) => sum + bucket[key], 0))));
  const step = labelStep(buckets.length, 8);
  const days = dayMarks(buckets, unit);
  const current = active === null ? undefined : buckets[active];

  // Esconder a última série volta a mostrar todas: gráfico vazio pareceria falta de dados.
  const toggle = (key: Series) => setHidden(() => {
    const next = visible.some((item) => item.key === key)
      ? visible.filter((item) => item.key !== key)
      : [...visible, ...series.filter((item) => item.key === key)];
    return next.length === 0 ? [] : series.filter((item) => !next.includes(item)).map((item) => item.key);
  });

  const onKeyDown = (event: KeyboardEvent) => {
    const last = buckets.length - 1;
    const next = event.key === "ArrowRight" ? Math.min(last, (active ?? -1) + 1)
      : event.key === "ArrowLeft" ? Math.max(0, (active ?? last + 1) - 1)
        : event.key === "Home" ? 0 : event.key === "End" ? last : null;
    if (next === null) return;
    event.preventDefault();
    setActive(next);
  };

  return (
    <section className="dash-panel dash-chart" aria-busy={outdated || undefined}>
      <PanelHeader
        icon={<ChartColumn size={18} aria-hidden="true" />}
        title={t("Execuções por período")}
        description={t("{period}, pela hora em que terminaram", { period: periodLabel(history.period) })}
        actions={finished > 0 && (
          <>
            <p className="dash-chart__summary">
              <strong>{rate === null ? "—" : `${rate}%`}</strong><span>{t("de sucesso")}</span>
            </p>
            <InfoTip subject={t("Taxa de sucesso")} text={explainSuccessRate(history)} />
          </>
        )}
      />
      {finished === 0 ? (
        <EmptyState fill icon={<ChartColumn size={22} aria-hidden="true" />} title={t("Nenhuma execução terminou neste período")} description={t("Os resultados aparecem aqui quando um robô terminar.")} />
      ) : (
        <div className="dash-chart__body">
          <div className="dash-legend" role="group" aria-label={t("Mostrar ou ocultar resultados")}>
            {series.map((item) => (
              <button key={item.key} type="button" className={`dash-legend__item dash-series--${item.key}`} aria-pressed={visible.includes(item)} onClick={() => toggle(item.key)}>
                <span className="dash-swatch" aria-hidden="true" />{item.label}<strong>{totals[item.key].toLocaleString(intlLocale())}</strong>
              </button>
            ))}
          </div>
          <div
            className={`dash-plot${days.length > 0 ? " dash-plot--days" : ""}`}
            role="group"
            tabIndex={0}
            aria-label={unit === "hour" ? t("Gráfico de execuções. Use as setas para percorrer as horas.") : t("Gráfico de execuções. Use as setas para percorrer os dias.")}
            onKeyDown={onKeyDown}
            onBlur={() => setActive(null)}
            onPointerLeave={() => setActive(null)}
          >
            <div className="dash-plot__axis" aria-hidden="true">
              {axisTicks(top).reverse().map((tick) => <span key={tick}>{tick.toLocaleString(intlLocale())}</span>)}
            </div>
            <div className="dash-plot__area">
              <div className="dash-plot__grid" aria-hidden="true"><i /><i /><i /><i /><i /></div>
              <div className="dash-plot__columns" aria-hidden="true">
                {buckets.map((bucket, index) => (
                  <div key={bucket.start} className={`dash-column${index === active ? " is-active" : ""}`} onPointerEnter={() => setActive(index)} onPointerDown={() => setActive(index)}>
                    <div className="dash-column__stack">
                      {visible.filter(({ key }) => bucket[key] > 0).map(({ key }) => (
                        <span key={key} className={`dash-bar dash-series--${key}`} style={{ height: `${(bucket[key] / top) * 100}%` }} />
                      ))}
                    </div>
                    {index % step === 0 && <span className="dash-column__label">{bucketLabel(bucket.start, unit)}</span>}
                  </div>
                ))}
              </div>
              {days.map(({ index, label }) => (
                <span key={label} className={`dash-day${index > 0 ? " dash-day--change" : ""}`} data-side={index > buckets.length - 6 ? "left" : "right"} style={{ left: `${(index / buckets.length) * 100}%` }} aria-hidden="true"><span>{label}</span></span>
              ))}
              {current && active !== null && (
                <div className="dash-tooltip" role="status" data-side={active >= buckets.length / 2 ? "left" : "right"} style={{ left: `${((active + 0.5) / buckets.length) * 100}%` }}>
                  <strong>{bucketTitle(current.start, unit, history.start, until)}</strong>
                  {[...visible].reverse().map(({ key, label }) => (
                    <span key={key} className={`dash-series--${key}`}><i className="dash-swatch" aria-hidden="true" />{label}<b>{current[key].toLocaleString(intlLocale())}</b></span>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div className="sr-only">
            <table>
              <caption>{unit === "hour" ? t("Execuções terminadas por hora") : t("Execuções terminadas por dia")}</caption>
              <thead><tr><th scope="col">{t("Quando")}</th>{series.map(({ key, label }) => <th key={key} scope="col">{label}</th>)}</tr></thead>
              <tbody>
                {buckets.map((bucket) => (
                  <tr key={bucket.start}><th scope="row">{bucketTitle(bucket.start, unit, history.start, until)}</th>{series.map(({ key }) => <td key={key}>{bucket[key]}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
