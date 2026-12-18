"""
Rotas da tela Execuções e da ocupação das máquinas de IA.

O banco é SQLite em memória compartilhado entre threads (StaticPool): as
rotas rodam fora da thread do teste e precisam ver os mesmos dados.
"""

import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine as criar_engine_de_verdade
from sqlalchemy.pool import StaticPool

import test_baboon_assistant_runs as execucoes
import test_baboon_assistants as base

from api import baboon_assistants as api
from baboon import assistants_service as service

PREFIXO = "/baboon/assistants"
CHAVE = "0f8fad5b-d9cb-469f-a165-70867728950e"


def _engine_compartilhado(url, *args, **kwargs):
    return criar_engine_de_verdade(
        url, poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


class AssistantRunsApiTests(unittest.TestCase):
    _base = execucoes.AssistantRunsListingTests
    setUp_base = _base.setUp_base
    tearDown_base = _base.tearDown_base
    _run = _base._run
    _etapa = _base._etapa
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status

    def setUp(self):
        engine = mock.patch.object(base, "create_engine", _engine_compartilhado)
        engine.start()
        self.addCleanup(engine.stop)
        self._base.setUp(self)
        self.addCleanup(self._base.tearDown, self)
        self.operador = self._user("operador", self._role("Operação", [("Agents", "view")]))
        app = FastAPI()
        app.include_router(api.router)
        app.dependency_overrides[api.get_db] = lambda: self.db
        self.quem = {"usuario": self.admin}
        app.dependency_overrides[api.get_usuario_atual] = lambda: self.quem["usuario"]
        self.cliente = TestClient(app)
        self.cliente.__enter__()
        self.addCleanup(self.cliente.__exit__, None, None, None)

    def _como(self, usuario):
        self.quem["usuario"] = usuario
        return self.cliente

    def test_lista_paginada_com_quem_pode_cancelar(self):
        da_ana = self._run(self.ana, status="rodando", minutos=0)
        self._run(self.bruno, status="concluida", minutos=5)
        resposta = self._como(self.ana).get(f"{PREFIXO}/runs")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        pagina = resposta.json()
        self.assertEqual((pagina["total"], pagina["limit"], pagina["offset"]), (1, 50, 0))
        [item] = pagina["items"]
        self.assertEqual((item["id"], item["status"], item["can_cancel"]), (da_ana.id, "rodando", True))
        self.assertNotIn("steps", item)
        todas = self._como(self.admin).get(f"{PREFIXO}/runs", params={"limit": 1}).json()
        self.assertEqual((todas["total"], len(todas["items"])), (2, 1))
        self.assertFalse(todas["items"][0]["can_cancel"])

    def test_auditor_ve_todas_mas_nao_cancela_a_dos_outros(self):
        self._run(self.ana, status="rodando")
        [item] = self._como(self.auditor).get(f"{PREFIXO}/runs").json()["items"]
        self.assertFalse(item["can_cancel"])

    def test_estado_invalido_e_422_e_sem_permissao_e_403(self):
        self.assertEqual(self._como(self.admin).get(f"{PREFIXO}/runs", params={"status": "perdida"}).status_code, 422)
        self.assertEqual(self._como(self.operador).get(f"{PREFIXO}/runs").status_code, 403)

    def test_detalhe_traz_as_etapas_em_ordem(self):
        linha = self._run(self.ana, status="falhou", error_code="ia_falhou")
        self._etapa(linha.id, 2, status="falhou", name="consultar", kind="fonte", error_code="tempo_esgotado")
        self._etapa(linha.id, 1, status="ok", name="IA")
        resposta = self._como(self.ana).get(f"{PREFIXO}/runs/{linha.id}")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        dados = resposta.json()
        self.assertEqual([(e["position"], e["name"], e["error_code"]) for e in dados["steps"]],
                         [(1, "IA", None), (2, "consultar", "tempo_esgotado")])
        self.assertFalse(dados["can_cancel"])
        self.assertEqual(self._como(self.bruno).get(f"{PREFIXO}/runs/{linha.id}").status_code, 404)

    def test_detalhe_aceita_etapa_de_ferramenta_mcp(self):
        linha = self._run(self.ana, status="concluida")
        self._etapa(linha.id, 1, status="ok", name="IA")
        self._etapa(linha.id, 2, status="ok", name="render_chart", kind="mcp")
        resposta = self._como(self.ana).get(f"{PREFIXO}/runs/{linha.id}")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual([(e["kind"], e["name"]) for e in resposta.json()["steps"]],
                         [("ia", "IA"), ("mcp", "render_chart")])

    def test_cancelar_pela_chave_ou_pelo_numero(self):
        pela_chave = self._run(self.ana, status="rodando", run_key=CHAVE)
        resposta = self._como(self.ana).post(f"{PREFIXO}/runs/cancel", json={"run_key": CHAVE})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual((resposta.json()["id"], resposta.json()["cancel_requested"]), (pela_chave.id, True))
        pelo_numero = self._run(self.ana, status="rodando")
        self.assertEqual(self._como(self.bruno).post(
            f"{PREFIXO}/runs/cancel", json={"run_id": pelo_numero.id}).status_code, 404)
        self.assertEqual(self._como(self.admin).post(
            f"{PREFIXO}/runs/cancel", json={"run_id": pelo_numero.id}).status_code, 200)
        self.assertEqual(self._como(self.ana).post(f"{PREFIXO}/runs/cancel", json={}).status_code, 422)
        terminada = self._run(self.ana, status="concluida")
        self.assertEqual(self._como(self.ana).post(
            f"{PREFIXO}/runs/cancel", json={"run_id": terminada.id}).status_code, 409)

    def test_perguntar_repassa_a_chave_da_execucao(self):
        vistos = []

        def enviar(*_a, **kw):
            vistos.append(kw.get("run_key"))
            raise service.AssistantServiceError(409, "parou")

        with mock.patch.object(service, "enviar_pergunta", enviar):
            self._como(self.ana).post(
                f"{PREFIXO}/available/{self.assistente.id}/ask", json={"question": "Oi", "run_key": CHAVE})
            self._como(self.admin).post(
                f"{PREFIXO}/admin/assistants/{self.assistente.id}/draft/ask", json={"question": "Oi", "run_key": CHAVE})
        self.assertEqual(vistos, [CHAVE, CHAVE])
        self.assertEqual(self._como(self.ana).post(
            f"{PREFIXO}/available/{self.assistente.id}/ask", json={"question": "Oi", "run_key": "x" * 37},
        ).status_code, 422)

    def test_ocupacao_das_maquinas_pede_ver_devices(self):
        base.criar_maquina_ia(self.db, "ia-cheia", name="VM cheia", ai_max_concurrent=2, workload_role="rpa_ai")
        execucao = self._run(self.ana, status="rodando")
        self._etapa(execucao.id, 1, status="rodando", agent_id="ia-cheia")
        with mock.patch.object(service, "_robos_rodando", lambda _db, ids: {"ia-cheia": "Robo Folha"}):
            resposta = self._como(self.operador).get(f"{PREFIXO}/devices/occupancy")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        maquinas = {m["agent_id"]: m for m in resposta.json()}
        cheia = maquinas["ia-cheia"]
        self.assertEqual((cheia["running"], cheia["limit"], cheia["robot_name"]), (1, 2, "Robo Folha"))
        self.assertEqual(self._como(self.ana).get(f"{PREFIXO}/devices/occupancy").status_code, 403)
