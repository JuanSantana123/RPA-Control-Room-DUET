import os
import unittest
from unittest.mock import patch


os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test",
)

from executions import queue  # noqa: E402


def _candidato(execution_id, agent_id="AGENT-A"):
    return {"execution_id": execution_id, "agent_id": agent_id}


class QueueWaitingLogTests(unittest.TestCase):
    def setUp(self):
        queue._motivos_espera_registrados.clear()

    def tearDown(self):
        queue._motivos_espera_registrados.clear()

    def _ciclo(self, candidatos, resultados):
        with patch.object(queue, "reconciliar_execucoes_running"), patch.object(
            queue, "buscar_execucoes_fila", return_value=candidatos
        ), patch.object(
            queue, "_processar_execucao_queued", side_effect=resultados
        ), patch.object(
            queue, "registrar_espera_execucao_fila"
        ) as registrar:
            processadas = queue.processar_ciclo_fila()
        return processadas, registrar

    def test_same_reason_is_logged_once(self):
        espera = {"status": "waiting", "reason": "agent_busy"}

        _, primeiro = self._ciclo([_candidato(34)], [espera])
        _, segundo = self._ciclo([_candidato(34)], [espera])

        primeiro.assert_called_once_with(
            execution_id=34,
            agent_id="AGENT-A",
            reason="agent_busy",
            error_type=None,
        )
        segundo.assert_not_called()

    def test_new_reason_is_logged(self):
        self._ciclo([_candidato(34)], [{"status": "waiting", "reason": "agent_busy"}])

        _, registrar = self._ciclo(
            [_candidato(34)],
            [
                {
                    "status": "waiting",
                    "reason": "agent_unreachable",
                    "error_type": "ConnectionError",
                }
            ],
        )

        registrar.assert_called_once_with(
            execution_id=34,
            agent_id="AGENT-A",
            reason="agent_unreachable",
            error_type="ConnectionError",
        )

    def test_reasons_are_pruned_when_execution_leaves_queue(self):
        self._ciclo([_candidato(34)], [{"status": "waiting", "reason": "agent_busy"}])
        self._ciclo([], [])

        self.assertEqual(queue._motivos_espera_registrados, {})

        _, registrar = self._ciclo(
            [_candidato(34)], [{"status": "waiting", "reason": "agent_busy"}]
        )
        registrar.assert_called_once()

    def test_waiting_log_does_not_change_cycle_result(self):
        processadas, _ = self._ciclo(
            [_candidato(34, "AGENT-A"), _candidato(35, "AGENT-B")],
            [
                {"status": "waiting", "reason": "agent_reserved"},
                {"status": "dispatched", "execution_id": 35},
            ],
        )

        self.assertEqual(processadas, 1)
        self.assertEqual(queue._motivos_espera_registrados, {34: "agent_reserved"})

    def test_logged_fields_contain_no_secret_material(self):
        with self.assertLogs("control_room", level="INFO") as captured:
            queue.registrar_espera_execucao_fila(
                execution_id=34,
                agent_id="AGENT-A",
                reason="agent_unreachable",
                error_type="ConnectionError",
            )

        record = captured.records[0]
        self.assertEqual(record.event, "execution.queue.waiting")
        self.assertEqual(record.reason, "agent_unreachable")
        self.assertEqual(record.error_type, "ConnectionError")
        self.assertFalse(hasattr(record, "error_message"))
        self.assertNotIn("Bearer", record.getMessage())


if __name__ == "__main__":
    unittest.main()
