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

    def test_inicia_uma_vez_e_para(self):
        rodadas = []
        with patch.object(approval_monitor, "verificar_aprovacoes_vencidas", side_effect=lambda: rodadas.append(1)):
            approval_monitor.iniciar_monitor_aprovacoes()
            primeira = approval_monitor.approval_monitor_thread
            approval_monitor.iniciar_monitor_aprovacoes()
            self.assertIs(approval_monitor.approval_monitor_thread, primeira)
            approval_monitor.parar_monitor_aprovacoes(timeout_seconds=5)
        self.assertFalse(approval_monitor.monitor_aprovacoes_esta_ativo())
        self.assertIsNone(approval_monitor.approval_monitor_thread)
        # Roda logo ao iniciar, sem esperar os 30 segundos.
        self.assertGreaterEqual(len(rodadas), 1)


if __name__ == "__main__":
    unittest.main()
