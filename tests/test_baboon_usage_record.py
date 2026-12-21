"""Gravação do uso da IA: uma linha por chamada, só números.

- cada chamada à IA dentro de uma pergunta vira uma linha ligada à
  execução, ao agente e ao provedor;
- números do provedor ficam "medido"; sem números, "estimado";
- custo e moeda ficam vazios enquanto não há preço (nunca 0);
- falha ao gravar o uso nunca derruba a pergunta.
"""

import unittest
from unittest import mock

import test_baboon_assistants as base

from baboon import assistant_runs as runs
from baboon import assistants_service as service
from baboon import usage, usage_store
from models import BaboonAiUsage, BaboonAssistantRun


class UsoGravadoTests(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown_base = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _perguntar = base.AssistantsServiceTests._perguntar

    def setUp(self):
        self.setUp_base()
        runs.limpar_estado()

    def tearDown(self):
        runs.limpar_estado()
        self.tearDown_base()

    def _anotando(self, *chamadas):
        original = service.ai_provider.responder

        def responder(**kwargs):
            for uso, enviado in chamadas:
                usage.anotar(
                    uso, modelo_pedido=kwargs["model"], modelo_usado=kwargs["model"], conserto=False,
                    enviado=enviado, recebido={},
                )
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder)

    def _linhas(self):
        self.db.expire_all()
        return self.db.query(BaboonAiUsage).order_by(BaboonAiUsage.id).all()

    def test_cada_chamada_da_pergunta_vira_uma_linha(self):
        primeira = usage.Uso(
            entrada_total=115, entrada_sem_cache=10, cache_lido=100, cache_gravado=5, saida=20, raciocinio=7,
        )
        segunda = usage.Uso(entrada_total=3, entrada_sem_cache=3, saida=2)
        with self._anotando((primeira, {}), (segunda, {})):
            self._perguntar(self.ana)
        linhas = self._linhas()
        [execucao] = self.db.query(BaboonAssistantRun).all()
        self.assertEqual(len(linhas), 2)
        um = linhas[0]
        self.assertEqual((um.kind, um.origin), ("conversa", "medido"))
        self.assertEqual(um.run_id, execucao.id)
        self.assertEqual(um.assistant_id, self.assistente.id)
        self.assertEqual((um.provider_id, um.provider_name), (self.provedor.id, self.provedor.name))
        self.assertEqual(
            (um.input_tokens, um.input_uncached_tokens, um.cache_read_tokens, um.cache_write_tokens,
             um.output_tokens, um.reasoning_tokens),
            (115, 10, 100, 5, 20, 7),
        )
        self.assertIsNone(um.cost)
        self.assertIsNone(um.currency)
        self.assertEqual((linhas[1].input_tokens, linhas[1].output_tokens), (3, 2))

    def test_resposta_sem_numeros_fica_estimada(self):
        with self._anotando((usage.DESCONHECIDO, {"t": "x" * 400})):
            self._perguntar(self.ana)
        [linha] = self._linhas()
        self.assertEqual(linha.origin, "estimado")
        self.assertGreater(linha.input_tokens, 100)
        self.assertIsNone(linha.cache_read_tokens)

    def test_falha_ao_gravar_nao_derruba_a_pergunta(self):
        with mock.patch.object(usage_store, "_inserir", side_effect=RuntimeError("banco fora")):
            with self._anotando((usage.Uso(entrada_total=1, entrada_sem_cache=1, saida=1), {})):
                resposta = self._perguntar(self.ana)
        self.assertIn("30 dias", resposta["message"]["content"])
        self.assertEqual(self._linhas(), [])

    def test_conserto_do_json_tem_tipo_proprio(self):
        gravar = usage_store.gravador(self.db, tipo="reserva", assistente_id=self.assistente.id, provedor=self.provedor)
        gravar(usage.Medida(uso=usage.Uso(entrada_total=1, saida=1), origem="medido", conserto=True))
        gravar(usage.Medida(uso=usage.Uso(entrada_total=1, saida=1), origem="medido"))
        self.assertEqual([linha.kind for linha in self._linhas()], ["conserto_json", "reserva"])
        self.assertIsNone(self._linhas()[0].run_id)

    def test_linha_fica_ligada_a_etapa_da_ia_que_atendeu(self):
        original = service.ai_provider.responder
        etapas = []

        def responder(**kwargs):
            etapas.append(runs.abrir_passo(self.db, "ia", "pergunta"))
            usage.anotar(
                usage.Uso(entrada_total=1, entrada_sem_cache=1, saida=1), modelo_pedido=kwargs["model"],
                modelo_usado=kwargs["model"], conserto=False, enviado={}, recebido={},
            )
            # Chamada sem etapa nova (provedor direto): não herda a anterior.
            usage.anotar(
                usage.Uso(entrada_total=1, entrada_sem_cache=1, saida=1), modelo_pedido=kwargs["model"],
                modelo_usado=kwargs["model"], conserto=False, enviado={}, recebido={},
            )
            return original(**kwargs)

        with mock.patch.object(service.ai_provider, "responder", responder):
            self._perguntar(self.ana)
        linhas = self._linhas()
        self.assertIsNotNone(etapas[0])
        self.assertEqual([linha.step_id for linha in linhas], [etapas[0], None])

    def test_etapa_que_nao_e_da_ia_nao_vira_etapa_do_uso(self):
        original = service.ai_provider.responder

        def responder(**kwargs):
            runs.abrir_passo(self.db, "conhecimento", "busca")
            usage.anotar(
                usage.Uso(entrada_total=1, entrada_sem_cache=1, saida=1), modelo_pedido=kwargs["model"],
                modelo_usado=kwargs["model"], conserto=False, enviado={}, recebido={},
            )
            return original(**kwargs)

        with mock.patch.object(service.ai_provider, "responder", responder):
            self._perguntar(self.ana)
        self.assertEqual([linha.step_id for linha in self._linhas()], [None])


if __name__ == "__main__":
    unittest.main()
