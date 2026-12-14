import json
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from logs.service import listar_logs_service
from schemas.logs import LogsSuccessResponse


class LogsServiceTests(unittest.TestCase):
    def test_limite_e_aplicado_depois_do_filtro_e_metadados_sao_sanitizados(self):
        registros = [
            {"timestamp": "1", "level": "ERROR", "message": "primeiro", "exception": "segredo"},
            {"timestamp": "2", "level": "INFO", "message": "intermediario"},
            {"timestamp": "3", "level": "ERROR", "message": "segundo", "request_id": "req-3"},
            {"timestamp": "4", "level": "ERROR", "message": "terceiro", "event": "falha_teste"},
        ]

        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            arquivo.write_text(
                "\n".join(json.dumps(registro) for registro in registros),
                encoding="utf-8",
            )

            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(limit=2, level="ERROR")

        contrato = LogsSuccessResponse.model_validate(resposta)
        self.assertEqual(contrato.total, 3)
        self.assertTrue(contrato.truncated)
        self.assertEqual([item.message for item in contrato.logs], ["terceiro", "segundo"])
        self.assertNotIn("exception", resposta["logs"][0])

    def test_linhas_invalidas_nao_interrompem_a_consulta(self):
        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            arquivo.write_text(
                "invalido\n[]\n" + json.dumps({"level": "INFO", "message": "ok"}),
                encoding="utf-8",
            )

            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(limit=10)

        self.assertEqual(resposta["total"], 1)
        self.assertEqual(resposta["logs"][0]["message"], "ok")

    def test_dias_anteriores_completam_a_pagina_do_mais_recente_ao_mais_antigo(self):
        def escrever(caminho, mensagens):
            caminho.write_text(
                "\n".join(json.dumps({"level": "INFO", "message": m}) for m in mensagens),
                encoding="utf-8",
            )

        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            escrever(arquivo, ["hoje-1", "hoje-2"])
            escrever(Path(diretorio) / "control_room.log.2026-12-10", ["ontem-1", "ontem-2"])
            escrever(Path(diretorio) / "control_room.log.2026-12-09", ["anteontem"])

            with patch("logs.service.LOG_FILE", arquivo):
                pagina = listar_logs_service(limit=3)
                tudo = listar_logs_service(limit=10)

        self.assertEqual([item["message"] for item in pagina["logs"]], ["hoje-2", "hoje-1", "ontem-2"])
        self.assertTrue(pagina["truncated"])
        self.assertEqual(
            [item["message"] for item in tudo["logs"]],
            ["hoje-2", "hoje-1", "ontem-2", "ontem-1", "anteontem"],
        )
        self.assertFalse(tudo["truncated"])
        self.assertEqual(tudo["total"], 5)

    def _escrever(self, caminho, registros):
        caminho.write_text(
            "\n".join(json.dumps(registro) for registro in registros),
            encoding="utf-8",
        )

    def test_periodo_e_aplicado_antes_do_limite(self):
        registros = [
            {"timestamp": "2026-12-11T09:00:00.000Z", "level": "ERROR", "message": "antes"},
            {"timestamp": "2026-12-11T10:00:00.000Z", "level": "ERROR", "message": "dentro-1"},
            {"timestamp": "2026-12-11T11:00:00.000Z", "level": "INFO", "message": "dentro-2"},
            {"timestamp": "2026-12-11T12:00:00.000Z", "level": "ERROR", "message": "dentro-3"},
            {"timestamp": "2026-12-11T13:00:00.000Z", "level": "ERROR", "message": "depois"},
            {"level": "ERROR", "message": "sem-horario"},
        ]
        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            self._escrever(arquivo, registros)
            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(
                    limit=1,
                    level="ERROR",
                    start=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
                    end=datetime(2026, 12, 11, 12, tzinfo=timezone.utc),
                )

        self.assertEqual([item["message"] for item in resposta["logs"]], ["dentro-3"])
        self.assertEqual(resposta["total"], 2)
        self.assertTrue(resposta["truncated"])

    def test_periodo_sem_fuso_e_tratado_como_utc(self):
        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            self._escrever(arquivo, [
                {"timestamp": "2026-12-11T10:00:00.000Z", "message": "utc"},
            ])
            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(
                    start=datetime(2026, 12, 11, 10),
                    end=datetime(2026, 12, 11, 10),
                )
        self.assertEqual([item["message"] for item in resposta["logs"]], ["utc"])

    def test_periodo_le_somente_arquivos_rotacionados_do_intervalo(self):
        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            self._escrever(arquivo, [
                {"timestamp": "2026-12-12T08:00:00.000Z", "message": "hoje"},
            ])
            self._escrever(Path(diretorio) / "control_room.log.2026-12-10", [
                {"timestamp": "2026-12-10T08:00:00.000Z", "message": "dia-10"},
                {"timestamp": "2026-12-10T09:00:00.000Z", "message": "oculto", "ui_visible": False},
            ])
            antigo = Path(diretorio) / "control_room.log.2026-11-01"
            self._escrever(antigo, [
                {"timestamp": "2026-11-01T08:00:00.000Z", "message": "antigo"},
            ])
            lidos = []
            from logs import service as modulo
            original = modulo._ler_arquivo_de_log

            def espiao(caminho, **kwargs):
                lidos.append(caminho.name)
                return original(caminho, **kwargs)

            with patch("logs.service.LOG_FILE", arquivo), \
                    patch("logs.service._ler_arquivo_de_log", side_effect=espiao):
                resposta = listar_logs_service(
                    limit=10,
                    start=datetime(2026, 12, 10, tzinfo=timezone.utc),
                )

        self.assertEqual([item["message"] for item in resposta["logs"]], ["hoje", "dia-10"])
        self.assertFalse(resposta["truncated"])
        self.assertNotIn(antigo.name, lidos)

    def test_sem_periodo_mantem_registros_sem_horario(self):
        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            self._escrever(arquivo, [{"level": "INFO", "message": "sem-horario"}])
            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(limit=10)
        self.assertEqual(resposta["total"], 1)


    def test_filtro_por_execucao_e_aplicado_antes_do_limite(self):
        registros = [
            {"timestamp": "1", "level": "INFO", "message": "exec-7-a", "execution_id": 7},
            {"timestamp": "2", "level": "INFO", "message": "exec-7-b", "execution_id": "7"},
            {"timestamp": "3", "level": "INFO", "message": "exec-8", "execution_id": 8},
            {"timestamp": "4", "level": "INFO", "message": "sem-execucao"},
        ]

        with tempfile.TemporaryDirectory() as diretorio:
            arquivo = Path(diretorio) / "control_room.log"
            arquivo.write_text(
                "\n".join(json.dumps(registro) for registro in registros),
                encoding="utf-8",
            )

            with patch("logs.service.LOG_FILE", arquivo):
                resposta = listar_logs_service(limit=1, execution_id=7)
                sem_filtro = listar_logs_service(limit=10)

        self.assertEqual(resposta["total"], 2)
        self.assertTrue(resposta["truncated"])
        self.assertEqual([item["message"] for item in resposta["logs"]], ["exec-7-b"])
        self.assertEqual(sem_filtro["total"], 4)


if __name__ == "__main__":
    unittest.main()
