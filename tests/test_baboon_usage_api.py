"""IA: API de preços e de uso (tokens e custo).

Preços: ver com 'AIConnections:view', criar com 'AIConnections:manage'.
Uso: o resumo exige 'AIConnections:view'; na execução, quem vê a
execução vê os tokens, e o custo só aparece para quem vê os preços.
Medido e estimado nunca se somam; desconhecido nunca vira 0.
Tudo com banco SQLite em memória e valores falsos.
"""
import copy
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

import test_baboon_assistant_runs_api as runs_api
from api import baboon_assistants as api
from baboon import assistants_service as service
from baboon import usage
from baboon import provider_template as moldes
from models import BaboonAiUsage
from schemas.baboon_assistants import AIPriceItem, AIUsageCall, AIUsageSummary, ProviderTestResult

PREFIXO = runs_api.PREFIXO


class UsoApiTests(unittest.TestCase):
    _base = runs_api.AssistantRunsApiTests._base
    setUp_base = runs_api.AssistantRunsApiTests.setUp_base
    tearDown_base = runs_api.AssistantRunsApiTests.tearDown_base
    _etapa = runs_api.AssistantRunsApiTests._etapa
    _role = runs_api.AssistantRunsApiTests._role
    _user = runs_api.AssistantRunsApiTests._user
    _status = runs_api.AssistantRunsApiTests._status

    def setUp(self):
        runs_api.AssistantRunsApiTests.setUp(self)
        self.provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Falso", kind=None, model="modelo-a",
            base_url="https://falso.exemplo.test/v1", template=copy.deepcopy(moldes.molde_pronto("openai")),
            api_key="chave-falsa-1234",
        )

    _como = runs_api.AssistantRunsApiTests._como
    _run = runs_api.AssistantRunsApiTests._run

    def _uso(self, run=None, **campos):
        dados = dict(
            run_id=getattr(run, "id", None), provider_id=self.provedor.id, provider_name="Falso",
            model_requested="modelo-a", model_used="modelo-a", kind="conversa", origin="medido",
            input_tokens=100, input_uncached_tokens=100, output_tokens=20, created_at=datetime.utcnow(),
        )
        dados.update(campos)
        linha = BaboonAiUsage(**dados)
        self.db.add(linha)
        self.db.commit()
        return linha

    # ---------------- teste de conexão ----------------

    def _testar_conexao(self, modelo_usado):
        def falso(_molde, _chave, modelo, _url, **_extras):
            if modelo_usado:
                usage.anotar(usage.Uso(entrada_total=2, entrada_sem_cache=2, saida=1), modelo_pedido=modelo,
                             modelo_usado=modelo_usado, conserto=False, enviado={}, recebido={})

        with mock.patch.object(service.ai_provider, "testar_conexao", falso), \
                mock.patch.object(service.ai_remote, "criar_transporte", return_value=None):
            resposta = self._como(self.admin).post(f"{PREFIXO}/admin/providers/{self.provedor.id}/test")
        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.json()
        self.assertEqual(set(corpo), set(ProviderTestResult.model_fields))
        return corpo["model_requested"], corpo["model_used"]

    def test_teste_de_conexao_diz_o_modelo_pedido_e_o_usado(self):
        self.assertEqual(self._testar_conexao("modelo-a-0317"), ("modelo-a", "modelo-a-0317"))

    def test_teste_de_conexao_sem_medida_nao_inventa_modelo(self):
        self.assertEqual(self._testar_conexao(None), (None, None))

    # ---------------- preços ----------------

    def test_criar_e_listar_preco(self):
        resposta = self._como(self.admin).post(f"{PREFIXO}/admin/ai-prices", json={
            "provider_id": self.provedor.id, "model": "modelo-a", "currency": "USD",
            "input_per_million": "3", "output_per_million": "15",
        })
        self.assertEqual(resposta.status_code, 201, resposta.text)
        criado = resposta.json()
        self.assertEqual((criado["version"], criado["current"]), (1, True))
        self.assertEqual(Decimal(criado["input_per_million"]), Decimal("3"))
        self.assertIsNone(criado["cache_read_per_million"])
        lista = self._como(self.admin).get(f"{PREFIXO}/admin/ai-prices").json()
        self.assertEqual([p["id"] for p in lista], [criado["id"]])
        self.assertEqual(set(lista[0]), set(AIPriceItem.model_fields))

    def test_preco_exige_permissao(self):
        self.assertEqual(self._como(self.operador).get(f"{PREFIXO}/admin/ai-prices").status_code, 403)
        resposta = self._como(self.operador).post(f"{PREFIXO}/admin/ai-prices", json={
            "provider_id": self.provedor.id, "model": "modelo-a", "currency": "USD", "input_per_million": "1",
        })
        self.assertEqual(resposta.status_code, 403)

    def test_preco_invalido_volta_422_sem_detalhe_tecnico(self):
        resposta = self._como(self.admin).post(f"{PREFIXO}/admin/ai-prices", json={
            "provider_id": self.provedor.id, "model": "modelo-a", "currency": "U$1", "input_per_million": "1",
        })
        self.assertEqual(resposta.status_code, 422)
        self.assertNotIn("Traceback", resposta.text)

    # ---------------- resumo ----------------

    def test_resumo_separa_medido_estimado_e_desconhecido(self):
        self._uso(cost=Decimal("0.00060000"), currency="USD")
        self._uso(origin="estimado", input_tokens=40, input_uncached_tokens=40, output_tokens=8)
        self._uso(origin="desconhecido", input_tokens=None, input_uncached_tokens=None, output_tokens=None)
        resposta = self._como(self.admin).get(f"{PREFIXO}/admin/ai-usage/summary", params={"days": 30})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        resumo = resposta.json()
        self.assertEqual(set(resumo), set(AIUsageSummary.model_fields))
        total = resumo["totals"]
        self.assertEqual(total["calls"], 3)
        self.assertEqual((total["measured"]["calls"], total["measured"]["input_tokens"]), (1, 100))
        self.assertEqual((total["estimated"]["calls"], total["estimated"]["input_tokens"]), (1, 40))
        self.assertEqual(total["unknown_calls"], 1)
        self.assertEqual(total["calls_without_cost"], 2)
        self.assertEqual([(c["currency"], Decimal(c["amount"])) for c in total["costs"]],
                         [("USD", Decimal("0.0006"))])
        [grupo] = resumo["groups"]
        self.assertEqual((grupo["provider_name"], grupo["model"], grupo["totals"]["calls"]), ("Falso", "modelo-a", 3))

    def test_resumo_respeita_o_periodo(self):
        self._uso(created_at=datetime.utcnow() - timedelta(days=40))
        resumo = self._como(self.admin).get(f"{PREFIXO}/admin/ai-usage/summary", params={"days": 30}).json()
        self.assertEqual(resumo["totals"]["calls"], 0)
        self.assertEqual(resumo["totals"]["costs"], [])

    def test_resumo_exige_ver_conexoes(self):
        resposta = self._como(self.operador).get(f"{PREFIXO}/admin/ai-usage/summary")
        self.assertEqual(resposta.status_code, 403)

    # ---------------- na execução ----------------

    def test_execucao_mostra_tokens_e_custo_so_para_quem_ve_precos(self):
        run = self._run(self.ana, status="concluida")
        self._uso(run, cost=Decimal("0.00060000"), currency="USD")
        partes = dict(rules=60, instructions=20, tools=0, history=0, tool_results=0, attachments=0, message=20)
        self._uso(run, kind="reserva", attempt=2, origin="estimado", no_cost_reason="modelo_sem_preco",
                  input_parts=partes)
        admin = self._como(self.admin).get(f"{PREFIXO}/runs/{run.id}").json()
        self.assertTrue(admin["usage"]["cost_visible"])
        self.assertEqual([c["kind"] for c in admin["usage"]["calls"]], ["conversa", "reserva"])
        self.assertEqual(set(admin["usage"]["calls"][0]), set(AIUsageCall.model_fields))
        self.assertEqual(Decimal(admin["usage"]["calls"][0]["cost"]), Decimal("0.0006"))
        self.assertEqual([c["no_cost_reason"] for c in admin["usage"]["calls"]], [None, "modelo_sem_preco"])
        self.assertEqual([c["input_parts"] for c in admin["usage"]["calls"]], [None, partes])
        dona = self._como(self.ana).get(f"{PREFIXO}/runs/{run.id}").json()
        self.assertEqual([c["no_cost_reason"] for c in dona["usage"]["calls"]], [None, None])
        self.assertEqual(dona["usage"]["calls"][1]["input_parts"], partes)
        self.assertFalse(dona["usage"]["cost_visible"])
        self.assertEqual(dona["usage"]["calls"][0]["input_tokens"], 100)
        self.assertTrue(all(c["cost"] is None and c["currency"] is None for c in dona["usage"]["calls"]))
        self.assertEqual(dona["usage"]["totals"]["costs"], [])

    def test_execucao_sem_uso_tem_lista_vazia(self):
        run = self._run(self.ana, status="concluida")
        uso = self._como(self.ana).get(f"{PREFIXO}/runs/{run.id}").json()["usage"]
        self.assertEqual((uso["calls"], uso["totals"]["calls"]), ([], 0))
