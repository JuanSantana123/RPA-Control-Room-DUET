import type { ComponentProps } from "react";

import { useServerNow } from "../../hooks/dashboard/useServerNow";
import ExecutionDetailsModal from "../executions/ExecutionDetailsModal";

interface DashboardExecutionDetailsProps extends Omit<ComponentProps<typeof ExecutionDetailsModal>, "now"> {
  generatedAt: string | null;
  receivedAt: number | null;
  /** Último horário confirmado, quando as execuções pararam de atualizar. */
  frozenAt: number | null;
}

/** Detalhes da execução com o mesmo relógio do restante da Visão geral. */
export default function DashboardExecutionDetails({ generatedAt, receivedAt, frozenAt, ...details }: DashboardExecutionDetailsProps) {
  const now = useServerNow(generatedAt, receivedAt, 1000);
  return <ExecutionDetailsModal {...details} now={frozenAt ?? now} />;
}
