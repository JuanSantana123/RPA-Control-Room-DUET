"""Monitor que vence as aprovações dos assistentes. Sem banco nem ambiente reais."""

import unittest
from unittest.mock import MagicMock, patch

from baboon import approval_monitor


class MonitorDeAprovacoesTests(unittest.TestCase):
    def test_rodada_vence_e_fecha_a_sessao_do_banco(self):
        db = MagicMock()
        with patch.object(approval_monitor.assistants_service, "vencer_aprovacoes", return_value=2) as vencer:
            self.assertEqual(approval_monitor.verificar_aprovacoes_vencidas(lambda: db), 2)
        vencer.assert_called_once_with(db)
        db.close.assert_called_once()

    def test_falha_nao_derruba_o_monitor(self):
        db = MagicMock()
        with patch.object(approval_monitor.assistants_service, "vencer_aprovacoes", side_effect=RuntimeError("x")):
            self.assertEqual(approval_monitor.verificar_aprovacoes_vencidas(lambda: db), 0)
        db.rollback.assert_called_once()
        db.close.assert_called_once()

    def test_ao_iniciar_encerra_as_execucoes_que_ficaram_rodando(self):
        db = MagicMock()
        with patch.object(approval_monitor.assistant_runs, "marcar_interrompidas", return_value=3) as marcar:
            self.assertEqual(approval_monitor.encerrar_execucoes_interrompidas(lambda: db), 3)
        marcar.assert_called_once_with(db)
        db.close.assert_called_once()

    def test_falha_ao_encerrar_interrompidas_nao_derruba_o_inicio(self):
        db = MagicMock()
        with patch.object(approval_monitor.assistant_runs, "marcar_interrompidas", side_effect=RuntimeError("x")):
            self.assertEqual(approval_monitor.encerrar_execucoes_interrompidas(lambda: db), 0)
        db.rollback.assert_called_once()
        db.close.assert_called_once()

    def test_inicia_uma_vez_e_para(self):
        rodadas = []
        inicios = []
        with patch.object(approval_monitor, "verificar_aprovacoes_vencidas", side_effect=lambda: rodadas.append(1)), \
                patch.object(approval_monitor, "encerrar_execucoes_interrompidas", side_effect=lambda: inicios.append(1)):
            approval_monitor.iniciar_monitor_aprovacoes()
            primeira = approval_monitor.approval_monitor_thread
            approval_monitor.iniciar_monitor_aprovacoes()
            self.assertIs(approval_monitor.approval_monitor_thread, primeira)
            approval_monitor.parar_monitor_aprovacoes(timeout_seconds=5)
        self.assertFalse(approval_monitor.monitor_aprovacoes_esta_ativo())
        self.assertIsNone(approval_monitor.approval_monitor_thread)
        # Roda logo ao iniciar, sem esperar os 30 segundos.
        self.assertGreaterEqual(len(rodadas), 1)
        # As execuções que o Lion deixou rodando são encerradas uma vez, antes da primeira rodada.
        self.assertEqual(inicios, [1])


if __name__ == "__main__":
    unittest.main()
