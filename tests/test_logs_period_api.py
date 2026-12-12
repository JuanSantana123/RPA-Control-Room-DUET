import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from api import logs as logs_api


class LogsPeriodApiTests(unittest.TestCase):
    """O router valida o período antes de delegar ao service."""

    def test_periodo_invertido_retorna_422_sem_consultar_arquivo(self):
        with patch.object(logs_api, "listar_logs_service") as servico:
            resposta = logs_api.listar_logs(
                limit=200,
                level=None,
                start=datetime(2026, 12, 11, 12, tzinfo=timezone.utc),
                end=datetime(2026, 12, 11, 10),
                usuario=None,
            )
        self.assertEqual(resposta.status_code, 422)
        corpo = json.loads(resposta.body)
        self.assertEqual(corpo["status"], "error")
        servico.assert_not_called()

    def test_sem_periodo_encaminha_none(self):
        retorno = {"status": "success", "logs": [], "total": 0, "truncated": False}
        with patch.object(logs_api, "listar_logs_service", return_value=retorno) as servico:
            resposta = logs_api.listar_logs(
                limit=200, level=None, start=None, end=None, usuario=None,
            )
        self.assertIs(resposta, retorno)
        servico.assert_called_once_with(limit=200, level=None, start=None, end=None)


if __name__ == "__main__":
    unittest.main()
