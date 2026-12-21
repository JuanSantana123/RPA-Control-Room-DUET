"""Para onde foi a entrada de cada chamada, e por que um custo ficou vazio.

- a divisão é estimada pelo tamanho dos textos, mas soma sempre o total
  de entrada da chamada; só números são guardados, nunca o texto;
- "message" é só o que a pessoa escreveu: resumo da memória conta como
  histórico e anexos têm a parte deles;
- sem total conhecido, ou em chamada sem divisão, fica vazio;
- custo vazio guarda um código curto com o motivo.
"""

import copy
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import test_baboon_agents_e2 as motor
import test_baboon_usage_record as gravado

from baboon import ai_provider, chat_attachments, pricing, usage
from baboon import assistants_service as service
from baboon import provider_template as moldes
from baboon.ai_provider import ToolOutcome, ToolSpec


def _preco(**valores):
    base = dict(input_per_million=None, output_per_million=None, cache_read_per_million=None,
                cache_write_per_million=None, currency="USD", id=1)
    return SimpleNamespace(**{**base, **valores})


def _claude(entrada, *blocos, motivo="end_turn"):
    return (200, {"content": list(blocos), "stop_reason": motivo, "model": "modelo-x",
                  "usage": {"input_tokens": entrada, "output_tokens": 5}})


_OK = {"type": "text", "text": "ok"}


class RepartirTests(unittest.TestCase):
    def test_soma_sempre_o_total(self):
        for total in (0, 1, 7, 52, 154, 99_991):
            partes = usage.repartir(total, {"rules": 333, "instructions": 333, "message": 334})
            self.assertEqual(set(partes), set(usage.PARTES_DA_ENTRADA))
            self.assertEqual(sum(partes.values()), total)

    def test_segue_a_proporcao(self):
        partes = usage.repartir(100, {"rules": 750, "tools": 250})
        self.assertEqual((partes["rules"], partes["tools"], partes["message"]), (75, 25, 0))

    def test_sem_total_ou_sem_texto_fica_vazio(self):
        self.assertIsNone(usage.repartir(None, {"message": 10}))
        self.assertIsNone(usage.repartir(10, {"message": 0}))
        self.assertIsNone(usage.repartir(10, None))


class DivisaoDaChamadaTests(unittest.TestCase):
    def _chamar(self, respostas, **extras):
        medidas = []
        pedido = dict(
            template=copy.deepcopy(moldes.MOLDE_CLAUDE), api_key="chave-falsa", model="modelo-x",
            base_url="https://ia.exemplo/v1", instructions="", history=[], question="oi", tools=[],
            executar=lambda nome, texto: ToolOutcome(text="resultado " * 200),
            transport=motor._transporte(respostas, []),
        )
        with usage.gravando(medidas.append):
            ai_provider.responder(**{**pedido, **extras})
        return [m.partes for m in medidas]

    def test_oi_sem_instrucao_e_quase_tudo_regra_do_lion(self):
        [partes] = self._chamar([_claude(200, _OK)])
        self.assertEqual(sum(partes.values()), 200)
        self.assertGreater(partes["rules"], 190)
        self.assertLessEqual(partes["message"], 2)
        self.assertEqual((partes["instructions"], partes["tools"], partes["history"], partes["tool_results"]),
                         (0, 0, 0, 0))

    def test_instrucoes_e_historico_tem_a_parte_deles(self):
        [partes] = self._chamar(
            [_claude(1000, _OK)], instructions="Seja breve. " * 50, history=[("user", "a" * 300), ("assistant", "b" * 300)],
        )
        self.assertGreater(partes["instructions"], 100)
        self.assertGreater(partes["history"], 100)

    def test_acento_nao_pesa_mais_que_letra_comum(self):
        [partes] = self._chamar([_claude(1000, _OK)], history=[("user", "ç" * 400)], question="c" * 400)
        self.assertLessEqual(abs(partes["history"] - partes["message"]), 1)

    def test_resumo_e_anexo_dentro_da_pergunta_nao_contam_como_mensagem(self):
        [partes] = self._chamar(
            [_claude(1000, _OK)], question="r" * 500 + "oi" + "x" * 300,
            na_pergunta={"history": 500, "attachments": 300},
        )
        self.assertLessEqual(partes["message"], 2)
        self.assertGreater(partes["history"], partes["attachments"])
        self.assertGreater(partes["attachments"], 100)

    def test_resultado_da_ferramenta_so_pesa_na_chamada_seguinte(self):
        pedido = {"type": "tool_use", "id": "t1", "name": "busca", "input": {"consulta": "x"}}
        primeira, segunda = self._chamar(
            [_claude(500, pedido, motivo="tool_use"), _claude(1200, _OK)], tools=[ToolSpec("busca", "Busca textos.")],
        )
        self.assertGreater(primeira["tools"], 0)
        self.assertEqual(primeira["tool_results"], 0)
        self.assertGreater(segunda["tool_results"], 500)
        self.assertEqual(sum(segunda.values()), 1200)

    def test_falha_na_divisao_nunca_derruba_a_pergunta(self):
        pedido = {"type": "tool_use", "id": "t1", "name": "busca", "input": {"consulta": "x"}}
        ferramenta = [ToolSpec("busca", "Busca textos.")]
        for alvo in ((ai_provider, "_partes_do_pedido"), (usage, "tamanho"), (usage, "repartir")):
            with self.subTest(alvo[1]), mock.patch.object(*alvo, side_effect=TypeError("falha")):
                partes = self._chamar([_claude(100, pedido, motivo="tool_use"), _claude(900, _OK)], tools=ferramenta)
                self.assertEqual(partes, [None, None])

    def test_conserto_de_json_e_regra_do_lion_e_a_resposta_errada_e_historico(self):
        errada = {"type": "text", "text": "não é json " * 40}
        primeira, segunda = self._chamar(
            [_claude(500, errada), _claude(700, {"type": "text", "text": "{}"})], output_format="json",
        )
        self.assertEqual(primeira["history"], 0)
        self.assertGreater(segunda["history"], 0)
        self.assertEqual(segunda["tool_results"], 0)


class MotivoSemCustoTests(unittest.TestCase):
    USO = usage.Uso(entrada_total=12, entrada_sem_cache=10, cache_lido=2, saida=5)

    def test_motivos(self):
        completo = _preco(input_per_million=Decimal(1), output_per_million=Decimal(1), cache_read_per_million=Decimal(1))
        self.assertEqual(pricing.calcular(self.USO, completo), (Decimal("0.00001700"), None))
        self.assertEqual(pricing.calcular(self.USO, None), (None, "modelo_sem_preco"))
        sem_cache = _preco(input_per_million=Decimal(1), output_per_million=Decimal(1))
        self.assertEqual(pricing.calcular(self.USO, sem_cache), (None, "parte_sem_preco"))
        self.assertEqual(pricing.calcular(usage.Uso(entrada_total=5), completo), (None, "tokens_desconhecidos"))
        self.assertEqual(pricing.calcular(usage.DESCONHECIDO, None), (None, "tokens_desconhecidos"))


class DivisaoGravadaTests(unittest.TestCase):
    setUp_base = gravado.UsoGravadoTests.setUp_base
    tearDown_base = gravado.UsoGravadoTests.tearDown_base
    setUp = gravado.UsoGravadoTests.setUp
    tearDown = gravado.UsoGravadoTests.tearDown
    _role = gravado.UsoGravadoTests._role
    _user = gravado.UsoGravadoTests._user
    _perguntar = gravado.UsoGravadoTests._perguntar
    _linhas = gravado.UsoGravadoTests._linhas

    def _capturar(self, partes=None):
        original, pedidos = service.ai_provider.responder, []

        def responder(**kwargs):
            pedidos.append(kwargs)
            usage.anotar(usage.Uso(entrada_total=100, entrada_sem_cache=100, saida=2), modelo_pedido="modelo-a",
                         modelo_usado="modelo-a", conserto=False, enviado={}, recebido={}, partes=partes)
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder), pedidos

    def test_grava_a_divisao_e_o_motivo(self):
        troca, _ = self._capturar({"rules": 90, "message": 10})
        with troca:
            self._perguntar(self.ana)
        [linha] = self._linhas()
        self.assertEqual((linha.input_parts["rules"], linha.input_parts["message"]), (90, 10))
        self.assertEqual(linha.no_cost_reason, "modelo_sem_preco")

    def test_sem_divisao_fica_nulo_no_banco(self):
        from sqlalchemy import text

        troca, _ = self._capturar()
        with troca:
            self._perguntar(self.ana)
        self.assertEqual(
            self.db.execute(text("SELECT count(*) FROM baboon_ai_usage WHERE input_parts IS NULL")).scalar(), 1,
        )

    def test_servico_separa_resumo_e_anexos_da_mensagem(self):
        troca, pedidos = self._capturar()
        with troca, mock.patch.object(chat_attachments, "bloco_de_dados", return_value="ANEXO"), \
                mock.patch.object(service, "_com_resumo", lambda historico, pergunta, resumo: ([], "RESUMO" + pergunta)):
            self._perguntar(self.ana)
        self.assertEqual(pedidos[-1]["na_pergunta"], {"history": 6, "attachments": len("\n\nANEXO")})


if __name__ == "__main__":
    unittest.main()
