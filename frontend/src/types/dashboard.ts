/** Contrato de GET /dashboard/overview. Nulo significa "sem permissão", nunca zero. */
export type DashboardPeriod = "today" | "24h" | "7d" | "30d";

export interface DashboardDeviceStates {
  available: number;
  busy: number;
  maintenance: number;
  offline: number;
  stale: number;
  ai_only: number;
}

export interface DashboardOutcomes {
  success: number;
  error: number;
  cancelled: number;
  unknown: number;
}

export interface DashboardBucket extends DashboardOutcomes {
  start: string;
}

export interface DashboardHistory {
  period: DashboardPeriod;
  unit: "hour" | "day";
  start: string;
  totals: DashboardOutcomes;
  previous_errors: number;
  buckets: DashboardBucket[];
}

export interface DashboardUpcomingSchedule {
  id: number;
  robot_name: string;
  agent_name: string | null;
  next_run_at: string;
}

export type DashboardAlertKind =
  | "device_offline_with_work"
  | "device_offline"
  | "device_stale"
  | "queue_delayed"
  | "executions_failed"
  | "executions_unknown"
  | "schedule_overdue"
  | "schedule_missed";

export interface DashboardAlert {
  kind: DashboardAlertKind;
  severity: "critical" | "warning";
  count: number;
  names: string[];
  occurred_at: string | null;
}

export interface DashboardOverview {
  status: "success";
  generated_at: string;
  devices: { total: number; states: DashboardDeviceStates };
  robots_total: number;
  history: DashboardHistory | null;
  schedules: { total_active: number; upcoming: DashboardUpcomingSchedule[] } | null;
  alerts: DashboardAlert[] | null;
}
