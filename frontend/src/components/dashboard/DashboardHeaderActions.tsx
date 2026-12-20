import { useEffect, useRef, useState } from "react";
import { CalendarClock, ChevronDown, Monitor, Plus, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/useAuth";
import type { DashboardPeriod } from "../../types/dashboard";
import { DASHBOARD_PERIODS, parsePeriod } from "../../utils/dashboardOverview";
import { Button, IconButton } from "../ui/Button";
import { buttonClassName } from "../ui/buttonClasses";
import PremiumSelect from "../ui/PremiumSelect";
import { t } from "../../i18n/index.ts";

interface DashboardHeaderActionsProps {
  period: DashboardPeriod;
  showPeriod: boolean;
  refreshing: boolean;
  onPeriodChange: (period: DashboardPeriod) => void;
  onRefresh: () => void;
}

const SHORTCUTS = [
  { to: "/devices", get label() { return t("Dispositivos"); }, get description() { return t("Capacidade e conexão"); }, icon: Monitor, permission: "Agents:view" },
  { to: "/schedules", get label() { return t("Agendamentos"); }, get description() { return t("Rotinas automáticas"); }, icon: CalendarClock, permission: "Schedules:view" },
];

function QuickActions() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const shortcuts = SHORTCUTS.filter((shortcut) => can(shortcut.permission));

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  if (shortcuts.length === 0) return null;

  return (
    <div
      className="dash-quick"
      ref={rootRef}
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          event.stopPropagation();
          setOpen(false);
          rootRef.current?.querySelector("button")?.focus();
        }
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <Button aria-expanded={open} aria-controls="dashboard-quick-actions" onClick={() => setOpen((current) => !current)}>
        {t("Ações rápidas")}<ChevronDown size={16} aria-hidden="true" />
      </Button>
      {open && (
        <nav id="dashboard-quick-actions" className="dash-quick__menu" aria-label={t("Ações rápidas")}>
          {shortcuts.map(({ to, label, description, icon: Icon }) => (
            <Link key={to} to={to} className="dash-quick__item">
              <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
              <span><strong>{label}</strong><small>{description}</small></span>
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}

export default function DashboardHeaderActions({ period, showPeriod, refreshing, onPeriodChange, onRefresh }: DashboardHeaderActionsProps) {
  const { can } = useAuth();

  return (
    <div className="dash-actions">
      {showPeriod && (
        <div className="dash-actions__period">
          <PremiumSelect aria-label={t("Período dos resultados")} value={period} onChange={(event) => onPeriodChange(parsePeriod(event.target.value))}>
            {DASHBOARD_PERIODS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
          </PremiumSelect>
        </div>
      )}
      <IconButton
        variant="secondary"
        label={t("Atualizar Visão geral")}
        tooltip={t("Atualizar")}
        icon={<RefreshCw size={17} aria-hidden="true" className={refreshing ? "dash-spin" : undefined} />}
        disabled={refreshing}
        onClick={onRefresh}
      />
      <QuickActions />
      {can("Development:create") && (
        <Link to="/automations/build?action=new" className={buttonClassName({ variant: "primary", className: "dash-actions__create" })}>
          <Plus size={17} aria-hidden="true" />{t("Criar automação")}
        </Link>
      )}
    </div>
  );
}
