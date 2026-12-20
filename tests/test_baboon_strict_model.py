"""Modo fixo estrito: o agente responde só com o modelo escolhido.

- o molde diz o que tirar do pedido (reservas do lado do provedor);
- resposta de outro modelo, ou com marcador de troca, é recusada;
- fora do modo estrito nada muda.
"""

import copy
import json
import unittest
from unittest import mock

import httpx2

from baboon import ai_provider
from baboon import provider_template as moldes


def _final(modelo="modelo-x", conteudo=None):
    return {
        "id": "m1", "model": modelo, "stop_reason": "end_turn",
        "usage": {"input_tokens": 3, "output_tokens": 2},
        "content": conteudo or [{"type": "text", "text": "São 30."}],
    }


class EstritoNoProvedorTests(unittest.TestCase):
    def _responder(self, respostas, *, estrito, molde=None):
        fila, vistos = list(respostas), []

        def handler(request):
            vistos.append((dict(request.headers), json.loads(request.content)))
            return httpx2.Response(200, json=fila.pop(0))

        resposta = ai_provider.responder(
            template=molde or moldes.MOLDE_CLAUDE, api_key="chave-falsa", model="modelo-x",
            base_url="https://ia.exemplo/v1", instructions="Seja breve.", history=[], question="Quantos dias?",
            tools=[], executar=lambda nome, texto: ai_provider.ToolOutcome(error="não"),
            transport=httpx2.MockTransport(handler), estrito=estrito,
        )
        return resposta, vistos

    def test_estrito_tira_as_reservas_do_provedor(self):
        _, vistos = self._responder([_final()], estrito=True)
        cabecalhos, corpo = vistos[0]
        self.assertNotIn("fallbacks", corpo)
        self.assertNotIn("anthropic-beta", cabecalhos)
        self.assertEqual(corpo["model"], "modelo-x")

    def test_sem_estrito_o_pedido_fica_igual(self):
        _, vistos = self._responder([_final()], estrito=False)
        cabecalhos, corpo = vistos[0]
        self.assertEqual(corpo["fallbacks"], "default")
        self.assertIn("anthropic-beta", cabecalhos)

    def test_estrito_recusa_outro_modelo(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._responder([_final("modelo-y")], estrito=True)
        self.assertEqual(erro.exception.code, "modelo_trocado")

    def test_estrito_recusa_marcador_de_troca(self):
        conteudo = [
            {"type": "text", "text": "parcial"}, {"type": "fallback", "model": "modelo-x"},
            {"type": "text", "text": "São 30."},
        ]
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._responder([_final(conteudo=conteudo)], estrito=True)
        self.assertEqual(erro.exception.code, "modelo_trocado")

    def test_sem_estrito_outro_modelo_vale(self):
        resposta, _ = self._responder([_final("modelo-y")], estrito=False)
        self.assertEqual(resposta.model, "modelo-y")

    def test_molde_sem_secao_estrita_so_confere_o_modelo(self):
        molde = copy.deepcopy(moldes.MOLDE_CLAUDE)
        del molde["pedido"]["no_modo_estrito"]
        _, vistos = self._responder([_final()], estrito=True, molde=molde)
        self.assertEqual(vistos[0][1]["fallbacks"], "default")


class MoldeEstritoTests(unittest.TestCase):
    def _molde(self, secao):
        molde = copy.deepcopy(moldes.MOLDE_CLAUDE)
        molde["pedido"]["no_modo_estrito"] = secao
        return molde

    def test_moldes_prontos_declaram_o_que_tirar(self):
        self.assertEqual(
            moldes.MOLDE_CLAUDE["pedido"]["no_modo_estrito"],
            {"tirar_do_corpo": ["fallbacks"], "tirar_dos_cabecalhos": ["anthropic-beta"]},
        )
        moldes.validar_molde(moldes.MOLDE_CLAUDE)

    def test_recusas(self):
        for secao in ([], {"outra": []}, {"tirar_do_corpo": "fallbacks"}, {"tirar_dos_cabecalhos": [""]},
                      {"tirar_do_corpo": [3]}):
            with self.subTest(secao=secao):
                with self.assertRaises(moldes.MoldeInvalido):
                    moldes.validar_molde(self._molde(secao))


if __name__ == "__main__":
    unittest.main()


import test_baboon_fallback_providers as reservas_base  # noqa: E402

from baboon import assistants_service as service  # noqa: E402
from models import BaboonAssistantAuditEvent, BaboonAssistantRelease  # noqa: E402


class EstritoNoAgenteTests(reservas_base._Reservas):
    """Com fixo estrito, o agente nunca troca de modelo: nem reserva, nem provedor reserva."""

    def _estrito(self):
        original = service.ai_provider.responder
        self.estritos = []

        def responder(**kwargs):
            self.estritos.append(kwargs.get("estrito"))
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder)

    def test_estrito_ignora_modelo_e_provedores_reserva(self):
        self._salvar(self.openai, fallback_model="claude-sonnet-5-5", strict_model=True)
        with self._com_falhas(claude_opus_5_5="limite_provedor"):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
        self.assertEqual(self.tentados, ["claude-opus-5-5"])

    def test_estrito_vai_no_pedido_e_na_versao(self):
        self._salvar(strict_model=True)
        with self._estrito():
            self._perguntar(self.ana)
        self.assertEqual(self.estritos, [True])
        versao = self.db.query(BaboonAssistantRelease).order_by(BaboonAssistantRelease.id.desc()).first()
        self.assertIs(versao.snapshot["strict_model"], True)

    def test_mudar_o_estrito_audita(self):
        self._salvar(strict_model=True, publicar=False)
        self._salvar(strict_model=True, publicar=False)
        self._salvar(strict_model=False, publicar=False)
        eventos = self.db.query(BaboonAssistantAuditEvent).filter(
            BaboonAssistantAuditEvent.event == "assistant.strict_model"
        ).count()
        self.assertEqual(eventos, 2)

    def test_versao_antiga_sem_o_campo_continua_igual(self):
        self._salvar(self.openai)
        versao = self.db.query(BaboonAssistantRelease).order_by(BaboonAssistantRelease.id.desc()).first()
        copia = dict(versao.snapshot)
        copia.pop("strict_model", None)
        versao.snapshot = copia
        self.db.commit()
        with self._estrito(), self._com_falhas(claude_opus_5_5="limite_provedor"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5"])
        self.assertEqual(self.estritos, [False])  # a reserva também vai sem estrito

    def test_valor_que_nao_e_booleano_e_recusado(self):
        self.assertEqual(self._status(lambda: self._salvar(strict_model="sim", publicar=False)), 422)


class ReservaDepoisDeAcaoTests(unittest.TestCase):
    """Reserva só existe no modo clássico, e ali função que age nunca roda:
    nem na primeira tentativa, nem na reserva. Assim, a reserva não repete ação."""

    def test_reserva_nao_roda_funcao_que_age(self):
        rodou = []
        kit = service._Ferramentas(mapa={}, specs=[], agem={"s1_pagar"}, usadas=[], avisos=[])
        kit.executar = lambda nome, texto: rodou.append(nome) or ai_provider.ToolOutcome(excerpts=[])
        primeira = kit.executar_sem_agir("s1_pagar", {"valor": 10})
        kit.nova_tentativa()
        reserva = kit.executar_sem_agir("s1_pagar", {"valor": 10})
        self.assertEqual(rodou, [])
        self.assertTrue(primeira.error and reserva.error)

    def test_consulta_igual_na_reserva_reaproveita_o_resultado(self):
        rodou = []
        kit = service._Ferramentas(mapa={}, specs=[], agem=set(), usadas=[], avisos=[])
        kit.executar = lambda nome, texto: rodou.append(nome) or ai_provider.ToolOutcome(excerpts=[])
        kit.executar_sem_agir("s1_buscar", {"texto": "férias"})
        kit.nova_tentativa()
        kit.executar_sem_agir("s1_buscar", {"texto": "férias"})
        self.assertEqual(rodou, ["s1_buscar"])
