"""Leitura de tokens pelo molde do provedor (resposta.uso).

Nada aqui chama um provedor real: as respostas são dicionários escritos
à mão e o transporte é httpx2.MockTransport, com chave falsa.

Regras:
- os caminhos vêm do molde, nada fixo por provedor;
- campo ausente, nulo ou inválido fica None (desconhecido), nunca 0;
- o molde diz se o cache já vem dentro da entrada e se o raciocínio já
  vem dentro da saída, para não contar duas vezes.
"""

import copy
import json
import unittest

import httpx2

from baboon import ai_provider
from baboon import provider_template as moldes
from baboon import usage


USO_CLAUDE = {
    "input_tokens": 10,
    "output_tokens": 20,
    "cache_read_input_tokens": 100,
    "cache_creation_input_tokens": 5,
    "output_tokens_details": {"thinking_tokens": 7},
}
USO_OPENAI = {
    "prompt_tokens": 120,
    "completion_tokens": 30,
    "prompt_tokens_details": {"cached_tokens": 100},
    "completion_tokens_details": {"reasoning_tokens": 8},
}


def _com_uso(molde: dict, uso) -> dict:
    novo = copy.deepcopy(molde)
    if uso is None:
        novo["resposta"].pop("uso", None)
    else:
        novo["resposta"]["uso"] = uso
    return novo


class MoldeDeUsoTests(unittest.TestCase):
    def test_moldes_prontos_trazem_uso_e_sao_validos(self):
        for molde in (moldes.MOLDE_CLAUDE, moldes.MOLDE_OPENAI):
            self.assertIn("uso", molde["resposta"])
            moldes.validar_molde(copy.deepcopy(molde))

    def test_uso_e_opcional(self):
        moldes.validar_molde(_com_uso(moldes.MOLDE_CLAUDE, None))

    def test_caminho_invalido_e_recusado(self):
        with self.assertRaises(moldes.MoldeInvalido) as erro:
            moldes.validar_molde(_com_uso(moldes.MOLDE_CLAUDE, {"entrada": "usage..x"}))
        self.assertIn("resposta.uso.entrada", str(erro.exception))

    def test_marcador_precisa_ser_booleano(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_com_uso(moldes.MOLDE_CLAUDE, {"entrada": "usage.a", "cache_na_entrada": "sim"}))

    def test_chave_desconhecida_e_recusada(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_com_uso(moldes.MOLDE_CLAUDE, {"custo": "usage.cost"}))

    def test_uso_nao_aceita_variaveis(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_com_uso(moldes.MOLDE_CLAUDE, {"entrada": "{{modelo}}"}))


class LerUsoTests(unittest.TestCase):
    def test_claude_cache_fora_da_entrada_raciocinio_dentro_da_saida(self):
        uso = usage.ler_uso(moldes.MOLDE_CLAUDE["resposta"].get("uso"), {"usage": USO_CLAUDE})
        self.assertEqual(uso.entrada_total, 115)
        self.assertEqual(uso.entrada_sem_cache, 10)
        self.assertEqual(uso.cache_lido, 100)
        self.assertEqual(uso.cache_gravado, 5)
        self.assertEqual(uso.saida, 20)
        self.assertEqual(uso.raciocinio, 7)
        self.assertTrue(uso.conhecido)

    def test_openai_cache_dentro_da_entrada(self):
        uso = usage.ler_uso(moldes.MOLDE_OPENAI["resposta"].get("uso"), {"usage": USO_OPENAI})
        self.assertEqual(uso.entrada_total, 120)
        self.assertEqual(uso.entrada_sem_cache, 20)
        self.assertEqual(uso.cache_lido, 100)
        self.assertEqual(uso.saida, 30)
        self.assertEqual(uso.raciocinio, 8)

    def test_raciocinio_fora_da_saida_e_somado(self):
        regras = {"saida": "s", "raciocinio": "r", "raciocinio_na_saida": False}
        uso = usage.ler_uso(regras, {"s": 20, "r": 7})
        self.assertEqual(uso.saida, 27)
        self.assertEqual(uso.raciocinio, 7)

    def test_campo_ausente_fica_desconhecido_nunca_zero(self):
        uso = usage.ler_uso(moldes.MOLDE_CLAUDE["resposta"].get("uso"), {"usage": {"output_tokens": 4}})
        self.assertIsNone(uso.entrada_total)
        self.assertIsNone(uso.entrada_sem_cache)
        self.assertIsNone(uso.cache_lido)
        self.assertIsNone(uso.raciocinio)
        self.assertEqual(uso.saida, 4)

    def test_valores_invalidos_ficam_desconhecidos(self):
        for ruim in ("12", -3, True, 1.5, None, {"x": 1}):
            uso = usage.ler_uso({"entrada": "n"}, {"n": ruim})
            self.assertIsNone(uso.entrada_total, ruim)

    def test_sem_regras_tudo_desconhecido(self):
        uso = usage.ler_uso(None, {"usage": USO_CLAUDE})
        self.assertFalse(uso.conhecido)
        self.assertIsNone(uso.saida)

    def test_cache_maior_que_entrada_nao_fica_negativo(self):
        regras = {"entrada": "e", "cache_lido": "c", "cache_na_entrada": True}
        uso = usage.ler_uso(regras, {"e": 5, "c": 9})
        self.assertEqual(uso.entrada_sem_cache, 0)


def _transporte(respostas):
    fila = list(respostas)

    def handler(request):
        json.loads(request.content)
        return httpx2.Response(200, json=fila.pop(0))

    return httpx2.MockTransport(handler)


class RespostaComUsoTests(unittest.TestCase):
    def _responder(self, molde, respostas):
        return ai_provider.responder(
            template=molde, api_key="chave-falsa", model="modelo-x", base_url="https://ia.exemplo/v1",
            instructions="Seja breve.", history=[], question="Quantos dias?",
            tools=[ai_provider.ToolSpec("s1_buscar", "Busca.")],
            executar=lambda nome, texto: ai_provider.ToolOutcome(
                excerpts=[ai_provider.Excerpt(texto="trecho", arquivo="a.pdf")]
            ),
            transport=_transporte(respostas),
        )

    def test_cada_chamada_do_ciclo_tem_seu_uso(self):
        pedido = {
            "id": "m1", "model": "modelo-x", "stop_reason": "tool_use", "usage": USO_CLAUDE,
            "content": [{"type": "tool_use", "id": "t1", "name": "s1_buscar", "input": {"texto": "x"}}],
        }
        final = {
            "id": "m2", "model": "modelo-x", "stop_reason": "end_turn",
            "usage": {"input_tokens": 3, "output_tokens": 2},
            "content": [{"type": "text", "text": "São 30."}],
        }
        resposta = self._responder(moldes.MOLDE_CLAUDE, [pedido, final])
        self.assertEqual(len(resposta.usos), 2)
        self.assertEqual(resposta.usos[0].saida, 20)
        self.assertEqual(resposta.usos[1].entrada_total, 3)

    def test_molde_sem_uso_devolve_desconhecido(self):
        final = {
            "id": "m1", "model": "modelo-x", "stop_reason": "end_turn", "usage": USO_CLAUDE,
            "content": [{"type": "text", "text": "Oi."}],
        }
        resposta = self._responder(_com_uso(moldes.MOLDE_CLAUDE, None), [final])
        self.assertEqual(len(resposta.usos), 1)
        self.assertFalse(resposta.usos[0].conhecido)


class MedidaTests(unittest.TestCase):
    """Origem de cada número: medido, estimado ou desconhecido; nunca misturados."""

    def test_numeros_do_provedor_valem_como_medidos(self):
        uso = usage.Uso(entrada_total=10, entrada_sem_cache=10, saida=4)
        medida = usage.medir(uso, caracteres_enviados=4000, caracteres_recebidos=800)
        self.assertEqual(medida.origem, "medido")
        self.assertEqual(medida.uso, uso)

    def test_sem_numeros_estima_pelos_caracteres(self):
        medida = usage.medir(usage.DESCONHECIDO, caracteres_enviados=401, caracteres_recebidos=80)
        self.assertEqual(medida.origem, "estimado")
        self.assertEqual((medida.uso.entrada_total, medida.uso.saida), (101, 20))
        self.assertIsNone(medida.uso.cache_lido)
        self.assertIsNone(medida.uso.raciocinio)

    def test_sem_numeros_nem_caracteres_fica_desconhecido(self):
        medida = usage.medir(usage.DESCONHECIDO, caracteres_enviados=0, caracteres_recebidos=0)
        self.assertEqual(medida.origem, "desconhecido")
        self.assertFalse(medida.uso.conhecido)


class GravadorTests(RespostaComUsoTests):
    """Cada chamada do ciclo chega a quem grava, sem esperar a resposta final."""

    _PEDIDO = {
        "id": "m1", "model": "modelo-y", "stop_reason": "tool_use", "usage": USO_CLAUDE,
        "content": [{"type": "tool_use", "id": "t1", "name": "s1_buscar", "input": {"texto": "x"}}],
    }
    _FINAL = {
        "id": "m2", "model": "modelo-x", "stop_reason": "end_turn",
        "usage": {"input_tokens": 3, "output_tokens": 2},
        "content": [{"type": "text", "text": "São 30."}],
    }

    def test_cada_chamada_chega_ao_gravador(self):
        anotadas = []
        with usage.gravando(anotadas.append):
            self._responder(moldes.MOLDE_CLAUDE, [self._PEDIDO, self._FINAL])
        self.assertEqual(len(anotadas), 2)
        self.assertEqual([m.origem for m in anotadas], ["medido", "medido"])
        self.assertEqual([m.modelo_pedido for m in anotadas], ["modelo-x", "modelo-x"])
        self.assertEqual([m.modelo_usado for m in anotadas], ["modelo-y", "modelo-x"])
        self.assertEqual(anotadas[0].uso.saida, 20)
        self.assertFalse(any(m.conserto for m in anotadas))

    def test_fora_do_gravador_nada_e_anotado(self):
        anotadas = []
        with usage.gravando(anotadas.append):
            pass
        self._responder(moldes.MOLDE_CLAUDE, [self._PEDIDO, self._FINAL])
        self.assertEqual(anotadas, [])

    def test_gravador_com_erro_nao_quebra_a_resposta(self):
        def quebra(_medida):
            raise RuntimeError("banco fora")

        with usage.gravando(quebra):
            resposta = self._responder(moldes.MOLDE_CLAUDE, [self._PEDIDO, self._FINAL])
        self.assertEqual(resposta.text, "São 30.")


if __name__ == "__main__":
    unittest.main()
