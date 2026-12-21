"""Agentes: orçamento de IA (agente, pasta ou empresa; dia ou mês).

Sem orçamento nada muda. "Avisar" responde com aviso; "bloquear" para
antes de chamar a IA. Tudo com banco SQLite em memória e valores falsos.
"""

import unittest
from datetime import datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

import test_baboon_agent_profile as perfil
import test_baboon_usage_api as uso_api

from baboon import budgets
from baboon import assistants_service as service
from models import (
    BaboonAiBudget, BaboonAiUsage, BaboonAssistantAuditEvent, BaboonAssistantFolder, BaboonConversation, BaboonMessage,
)

URL = f"{uso_api.PREFIXO}/admin/ai-budgets"


class PeriodoTests(unittest.TestCase):
    def test_dia_e_mes_seguem_o_relogio_do_control_room(self):
        # 01:30 UTC do dia 1 ainda é dia 31 em São Paulo.
        agora = datetime(2027, 2, 1, 1, 30)
        with mock.patch.object(budgets, "get_control_room_timezone", return_value=ZoneInfo("America/Sao_Paulo")):
            self.assertEqual(budgets.inicio_do_periodo("day", agora), datetime(2027, 1, 31, 3, 0))
            self.assertEqual(budgets.inicio_do_periodo("month", agora), datetime(2027, 1, 1, 3, 0))


class _Orcamento(perfil._Conversa):
    def _criar(self, **campos):
        dados = {"scope": "agent", "assistant_id": self.assistente.id, "period": "day", "unit": "tokens",
                 "limit_value": "100", "action": "block"}
        dados.update(campos)
        return budgets.salvar(self.db, self.admin, budget_id=None, **dados)

    def _uso(self, assistente_id="este", **campos):
        dados = dict(
            assistant_id=self.assistente.id if assistente_id == "este" else assistente_id,
            kind="conversa", origin="medido", input_tokens=90, output_tokens=10, created_at=datetime.utcnow(),
        )
        dados.update(campos)
        self.db.add(BaboonAiUsage(**dados))
        self.db.commit()

    def _gasto(self, orcamento):
        [item] = [i for i in budgets.listar(self.db) if i["id"] == orcamento.id]
        return item


class ConferirTests(_Orcamento):
    def test_sem_orcamento_nada_muda(self):
        self._uso(input_tokens=10**8)
        self.assertEqual(self._perguntar(self.ana)["message"]["notices"], [])

    def test_bloqueia_antes_de_chamar_a_ia_e_audita(self):
        self._criar()
        self._uso()
        chamadas = len(self.respostas)
        with self.assertRaises(service.AssistantServiceError) as pego:
            self._perguntar(self.ana)
        self.assertEqual(pego.exception.status_code, 409)
        self.assertIn("orçamento de IA", pego.exception.message)
        self.assertEqual(len(self.respostas), chamadas)
        # Pergunta parada não deixa conversa vazia nem mensagem sem resposta.
        self.assertEqual((self.db.query(BaboonConversation).count(), self.db.query(BaboonMessage).count()), (0, 0))
        evento = self.db.query(BaboonAssistantAuditEvent).filter_by(event="ai_budget.block").one()
        self.assertEqual((evento.outcome, evento.assistant_id), ("denied", self.assistente.id))

    def test_abaixo_do_limite_responde_sem_aviso(self):
        self._criar(limit_value="101")
        self._uso()
        self.assertEqual(self._perguntar(self.ana)["message"]["notices"], [])

    def test_avisar_responde_com_aviso_sem_mostrar_valores(self):
        self._criar(action="warn")
        self._uso()
        [aviso] = self._perguntar(self.ana)["message"]["notices"]
        self.assertIn("orçamento de IA", aviso)
        self.assertNotIn("100", aviso)

    def test_uso_de_outro_periodo_ou_agente_nao_conta(self):
        orcamento = self._criar()
        self._uso(created_at=datetime(2020, 1, 1))
        self._uso(assistente_id=self.assistente.id + 999)
        self.assertEqual(self._gasto(orcamento)["spent"], 0)

    def test_empresa_soma_tudo_ate_o_que_nao_tem_agente(self):
        orcamento = self._criar(scope="global", assistant_id=None)
        self._uso()
        self._uso(assistente_id=None, kind="teste_conexao")
        self.assertEqual(self._gasto(orcamento)["spent"], 200)

    def test_pasta_inclui_as_subpastas(self):
        pai = BaboonAssistantFolder(name="Financeiro")
        self.db.add(pai)
        self.db.flush()
        filha = BaboonAssistantFolder(name="Fiscal", parent_id=pai.id)
        outra = BaboonAssistantFolder(name="RH")
        self.db.add_all([filha, outra])
        self.db.flush()
        self.assistente.folder_id = filha.id
        self.db.commit()
        do_pai = self._criar(scope="folder", assistant_id=None, folder_id=pai.id)
        da_outra = self._criar(scope="folder", assistant_id=None, folder_id=outra.id)
        self._uso()
        self.assertEqual((self._gasto(do_pai)["spent"], self._gasto(da_outra)["spent"]), (100, 0))
        self.assertEqual(self._gasto(do_pai)["target_name"], "Financeiro")
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 409)

    def test_dinheiro_soma_so_a_mesma_moeda_e_conta_o_que_ficou_fora(self):
        orcamento = self._criar(unit="money", currency="usd", limit_value="0,50")
        self._uso(cost=Decimal("0.30"), currency="USD")
        self._uso(cost=Decimal("9"), currency="BRL")
        self._uso(no_cost_reason="modelo_sem_preco")
        item = self._gasto(orcamento)
        self.assertEqual((item["spent"], item["uncounted_calls"], item["reached"]), (Decimal("0.30"), 2, False))
        self._perguntar(self.ana)
        self._uso(cost=Decimal("0.20"), currency="USD")
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 409)


class SalvarTests(_Orcamento):
    def test_recusa_dados_errados(self):
        for campos in (
            {"scope": "outro"}, {"period": "week"}, {"unit": "horas"}, {"action": "nada"},
            {"assistant_id": None}, {"assistant_id": 9999}, {"scope": "folder", "folder_id": None},
            {"limit_value": "0"}, {"limit_value": "-1"}, {"limit_value": "abc"}, {"limit_value": "NaN"},
            {"limit_value": "1.5"}, {"limit_value": "1" + "0" * 13},
            {"unit": "money", "currency": None}, {"unit": "money", "currency": "REAL"},
        ):
            with self.subTest(campos=campos):
                self.assertIn(self._status(lambda c=campos: self._criar(**c)), (404, 422))
        self.assertEqual(self.db.query(BaboonAiBudget).count(), 0)

    def test_repetido_recusa_mas_avisar_e_bloquear_convivem(self):
        self._criar()
        self.assertEqual(self._status(lambda: self._criar(limit_value="5")), 409)
        self._criar(action="warn", limit_value="80")

    def test_edita_exclui_e_audita(self):
        orcamento = self._criar()
        budgets.salvar(
            self.db, self.admin, budget_id=orcamento.id, scope="global", assistant_id=self.assistente.id,
            period="month", unit="tokens", currency="USD", limit_value="500", action="warn",
        )
        # O que não vale para a escolha feita fica vazio.
        self.assertEqual((orcamento.assistant_id, orcamento.currency, orcamento.limit_value), (None, None, 500))
        budgets.excluir(self.db, self.admin, orcamento.id)
        self.assertEqual(budgets.listar(self.db), [])
        self.assertEqual(self._status(lambda: budgets.excluir(self.db, self.admin, 9999)), 404)
        eventos = [e.event for e in self.db.query(BaboonAssistantAuditEvent).filter(
            BaboonAssistantAuditEvent.event.like("ai_budget.%")).order_by(BaboonAssistantAuditEvent.id)]
        self.assertEqual(eventos, ["ai_budget.create", "ai_budget.update", "ai_budget.delete"])


class OrcamentoApiTests(uso_api.UsoApiTests):
    def test_rotas_e_permissao(self):
        cliente = self._como(self.admin)
        corpo = {"scope": "global", "period": "month", "unit": "tokens", "limit_value": "1000", "action": "warn"}
        criado = cliente.post(URL, json=corpo)
        self.assertEqual(criado.status_code, 201, criado.text)
        self.assertFalse(criado.json()["reached"])
        numero = criado.json()["id"]
        editado = cliente.put(f"{URL}/{numero}", json={**corpo, "limit_value": "2000"})
        self.assertEqual(Decimal(editado.json()["limit_value"]), 2000)
        self.assertEqual(set(cliente.get(f"{URL}/targets").json()), {"agents", "folders"})
        comum = self._user("sem-ia", self._role("SemIA", []))
        self.assertEqual(self._como(comum).get(URL).status_code, 403)
        self.assertEqual(self._como(comum).post(URL, json=corpo).status_code, 403)
        self.assertEqual(self._como(comum).delete(f"{URL}/{numero}").status_code, 403)
        self.assertEqual(self._como(self.admin).delete(f"{URL}/{numero}").status_code, 200)


# Só os testes deste arquivo: os herdados já rodam no arquivo deles.
for _nome in [n for n in dir(uso_api.UsoApiTests) if n.startswith("test_")]:
    setattr(OrcamentoApiTests, _nome, None)


if __name__ == "__main__":
    unittest.main()
