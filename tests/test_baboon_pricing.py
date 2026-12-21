"""Preços por modelo e custo de cada chamada à IA.

- preço por milhão de tokens: entrada, saída, cache lido e cache gravado;
- editar cria uma versão nova: o custo já gravado nunca muda;
- falta o preço de algo que foi usado: custo vazio, nunca 0;
- preço com "vale a partir de" no futuro ainda não vale.
"""

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import test_baboon_assistants as base

from baboon import assistants_service as service
from baboon import pricing, usage, usage_store
from models import BaboonAiPrice, BaboonAiUsage, BaboonAssistantAuditEvent


class _Preco:
    def __init__(self, entrada=None, saida=None, cache_lido=None, cache_gravado=None):
        self.input_per_million = entrada
        self.output_per_million = saida
        self.cache_read_per_million = cache_lido
        self.cache_write_per_million = cache_gravado


USO = usage.Uso(entrada_total=115, entrada_sem_cache=10, cache_lido=100, cache_gravado=5, saida=20, raciocinio=7)


class CustoTests(unittest.TestCase):
    def test_soma_cada_parte_pelo_seu_preco(self):
        preco = _Preco(Decimal("3"), Decimal("15"), Decimal("0.3"), Decimal("3.75"))
        # 10*3 + 100*0.3 + 5*3.75 + 20*15 = 378.75 por milhão
        self.assertEqual(pricing.custo(USO, preco), Decimal("0.00037875"))

    def test_falta_preco_de_parte_usada_fica_vazio(self):
        self.assertIsNone(pricing.custo(USO, _Preco(Decimal("3"), Decimal("15"))))

    def test_parte_sem_tokens_nao_precisa_de_preco(self):
        uso = usage.Uso(entrada_total=10, entrada_sem_cache=10, saida=20)
        self.assertEqual(pricing.custo(uso, _Preco(Decimal("3"), Decimal("15"))), Decimal("0.00033"))

    def test_sem_preco_ou_sem_numeros_fica_vazio(self):
        self.assertIsNone(pricing.custo(USO, None))
        self.assertIsNone(pricing.custo(usage.DESCONHECIDO, _Preco(Decimal("3"), Decimal("15"))))
        self.assertIsNone(pricing.custo(usage.Uso(entrada_total=5), _Preco(Decimal("3"), Decimal("15"))))


class PrecosTests(unittest.TestCase):
    setUp = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status

    def _criar(self, **campos):
        dados = dict(
            provider_id=self.provedor.id, model="modelo-x", input_per_million="3", output_per_million="15",
            cache_read_per_million=None, cache_write_per_million=None, currency="USD",
        )
        dados.update(campos)
        return pricing.criar_preco(self.db, self.admin, **dados)

    def _gravar(self, uso):
        gravar = usage_store.gravador(self.db, tipo="conversa", provedor=self.provedor)
        gravar(usage.Medida(uso=uso, origem="medido", modelo_pedido="modelo-x", modelo_usado="modelo-x"))
        self.db.expire_all()
        return self.db.query(BaboonAiUsage).order_by(BaboonAiUsage.id.desc()).first()

    def test_editar_cria_versao_nova_e_audita(self):
        um = self._criar()
        dois = self._criar(input_per_million="4")
        self.assertEqual((um.version, dois.version), (1, 2))
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonAiPrice, um.id).input_per_million, Decimal("3"))
        eventos = self.db.query(BaboonAssistantAuditEvent).filter(BaboonAssistantAuditEvent.event == "ai_price.create")
        self.assertEqual(eventos.count(), 2)

    def test_custo_gravado_nao_muda_com_preco_novo(self):
        um = self._criar()
        uso = usage.Uso(entrada_total=1000, entrada_sem_cache=1000, saida=1000)
        antes = self._gravar(uso)
        self.assertEqual((antes.price_id, antes.cost, antes.currency), (um.id, Decimal("0.018"), "USD"))
        dois = self._criar(input_per_million="6")
        depois = self._gravar(uso)
        self.assertEqual((depois.price_id, depois.cost), (dois.id, Decimal("0.021")))
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonAiUsage, antes.id).cost, Decimal("0.018"))

    def test_sem_preco_custo_vazio(self):
        linha = self._gravar(usage.Uso(entrada_total=10, entrada_sem_cache=10, saida=1))
        self.assertEqual((linha.price_id, linha.cost, linha.currency), (None, None, None))

    def test_preco_do_futuro_ainda_nao_vale(self):
        self._criar(valid_from=datetime.utcnow() + timedelta(days=1))
        linha = self._gravar(usage.Uso(entrada_total=10, entrada_sem_cache=10, saida=1))
        self.assertIsNone(linha.cost)

    def test_data_com_fuso_vira_utc_sem_fuso(self):
        # A tela manda a data em ISO com fuso (ex.: 2026-01-01T12:00:00-03:00).
        quando = datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
        preco = self._criar(valid_from=quando)
        self.assertEqual(preco.valid_from, datetime(2026, 1, 1, 15, 0))
        self.assertEqual(len([p for p in pricing.listar_precos(self.db, self.provedor.id) if p["id"] == preco.id]), 1)

    def test_recusas(self):
        casos = [
            (422, dict(currency="real")),
            (422, dict(input_per_million="-1")),
            (422, dict(input_per_million="abc")),
            (422, dict(input_per_million=None, output_per_million=None)),
            (422, dict(model="  ")),
            (404, dict(provider_id=99999)),
        ]
        for codigo, campos in casos:
            with self.subTest(campos=campos):
                self.assertEqual(self._status(lambda: self._criar(**campos)), codigo)
        self.assertEqual(self.db.query(BaboonAiPrice).count(), 0)

    def test_listar_mostra_a_versao_vigente_primeiro(self):
        self._criar()
        self._criar(output_per_million="20")
        self._criar(model="modelo-y")
        lista = pricing.listar_precos(self.db)
        self.assertEqual([(p["model"], p["version"]) for p in lista], [("modelo-x", 2), ("modelo-x", 1), ("modelo-y", 1)])
        self.assertTrue(lista[0]["current"])
        self.assertFalse(lista[1]["current"])
        self.assertEqual(lista[0]["provider_name"], self.provedor.name)


if __name__ == "__main__":
    unittest.main()
