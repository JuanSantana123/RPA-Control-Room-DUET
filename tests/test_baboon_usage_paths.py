"""Uso da IA nos caminhos além da conversa comum.

- molde de sessão: a regra sessao.eventos.uso lê os tokens (e o modelo)
  de um evento; o Fixo estrito também vale ali;
- teste de conexão do provedor grava com o tipo "teste_conexao";
- embeddings leem resposta.uso do molde de vetores e gravam com o tipo
  "embeddings".

Nada aqui chama um provedor real: transporte httpx2.MockTransport,
chave falsa e banco SQLite em memória dos testes do serviço.
"""

import copy
import json
import types
import unittest
from unittest import mock

import httpx2

import test_baboon_assistants as base
import test_baboon_provider_session as fs

from baboon import ai_provider
from baboon import assistant_runs as runs
from baboon import assistants_service as service
from baboon import embedding_provider
from baboon import embedding_template
from baboon import knowledge_vectors
from baboon import provider_session as sessao
from baboon import provider_template as moldes
from baboon import usage, usage_store
from models import BaboonAiUsage


REGRA_USO = {
    "tipos": ["turn.usage"],
    "entrada": "usage.input_tokens",
    "saida": "usage.output_tokens",
    "cache_lido": "usage.cached_tokens",
    "cache_na_entrada": True,
    "modelo": "model",
}


def _molde_com_uso(regra=None) -> dict:
    molde = fs._molde_antigo()
    molde["sessao"]["eventos"]["uso"] = copy.deepcopy(REGRA_USO if regra is None else regra)
    return molde


def _evento_uso(modelo="computer-use-1", entrada=40, saida=6, cache=30):
    return {"type": "turn.usage", "model": modelo,
            "usage": {"input_tokens": entrada, "output_tokens": saida, "cached_tokens": cache}}


def _coletando():
    medidas: list[usage.Medida] = []
    return medidas, usage.gravando(medidas.append)


class MoldeDeSessaoComUsoTests(unittest.TestCase):
    def test_regra_de_uso_valida(self):
        moldes.validar_molde(_molde_com_uso())

    def test_regra_de_uso_sem_tipos_e_recusada(self):
        regra = {k: v for k, v in REGRA_USO.items() if k != "tipos"}
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_molde_com_uso(regra))

    def test_regra_de_uso_com_caminho_invalido_e_recusada(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_molde_com_uso({**REGRA_USO, "saida": "usage..[x"}))

    def test_regra_de_uso_com_flag_que_nao_e_booleana_e_recusada(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_molde_com_uso({**REGRA_USO, "cache_na_entrada": "sim"}))

    def test_regra_de_uso_com_campo_desconhecido_e_recusada(self):
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(_molde_com_uso({**REGRA_USO, "preco": "x"}))


class SessaoGravaUsoTests(unittest.TestCase):
    def test_evento_de_uso_chega_ao_gravador(self):
        provedor = fs.Provedor(roteiro=[[*fs._texto("Oi")[:-1], _evento_uso(), {"type": "turn.completed"}]])
        medidas, gravando = _coletando()
        with gravando:
            rodada = fs._perguntar(provedor, molde=_molde_com_uso())
        self.assertEqual(rodada.text, "Oi")
        [medida] = medidas
        self.assertEqual(medida.origem, "medido")
        self.assertEqual((medida.uso.entrada_total, medida.uso.entrada_sem_cache, medida.uso.cache_lido), (40, 10, 30))
        self.assertEqual(medida.uso.saida, 6)
        self.assertEqual((medida.modelo_pedido, medida.modelo_usado), ("computer-use-1", "computer-use-1"))

    def test_sem_regra_de_uso_nada_e_gravado(self):
        provedor = fs.Provedor(roteiro=[[_evento_uso(), *fs._texto("Oi")]])
        medidas, gravando = _coletando()
        with gravando:
            fs._perguntar(provedor)
        self.assertEqual(medidas, [])

    def test_evento_sem_modelo_fica_com_o_modelo_pedido(self):
        evento = _evento_uso()
        evento.pop("model")
        provedor = fs.Provedor(roteiro=[[evento, *fs._texto("Oi")]])
        medidas, gravando = _coletando()
        with gravando:
            fs._perguntar(provedor, molde=_molde_com_uso())
        self.assertEqual(medidas[0].modelo_usado, "computer-use-1")

    def test_fixo_estrito_recusa_outro_modelo_na_sessao(self):
        provedor = fs.Provedor(roteiro=[[_evento_uso(modelo="outro-modelo"), *fs._texto("Oi")]])
        medidas, gravando = _coletando()
        with gravando, self.assertRaises(ai_provider.ProviderError) as erro:
            sessao.perguntar(
                template=_molde_com_uso(), api_key=fs.CHAVE, model="computer-use-1", base_url=fs.BASE,
                instructions="x", question="Oi", tools=[], executar=lambda n, t: ai_provider.ToolOutcome(text=""),
                transport=provedor.transporte(), estrito=True,
            )
        self.assertEqual(erro.exception.code, "modelo_trocado")
        # A chamada foi feita e gasta: o uso fica gravado mesmo assim.
        self.assertEqual(len(medidas), 1)

    def test_sem_estrito_outro_modelo_so_fica_anotado(self):
        provedor = fs.Provedor(roteiro=[[_evento_uso(modelo="outro-modelo"), *fs._texto("Oi")]])
        medidas, gravando = _coletando()
        with gravando:
            fs._perguntar(provedor, molde=_molde_com_uso())
        self.assertEqual(medidas[0].modelo_usado, "outro-modelo")


def _transporte(respostas):
    fila = list(respostas)

    def handler(request):
        json.loads(request.content)
        return httpx2.Response(200, json=fila.pop(0))

    return httpx2.MockTransport(handler)


class TesteDeConexaoAnotaTests(unittest.TestCase):
    def test_teste_de_conexao_anota_o_uso(self):
        final = {
            "id": "m1", "model": "modelo-x", "stop_reason": "tool_use",
            "usage": {"input_tokens": 9, "output_tokens": 4},
            "content": [{"type": "tool_use", "id": "t1", "name": "eco", "input": {"texto": "ok"}}],
        }
        medidas, gravando = _coletando()
        with gravando:
            ai_provider.testar_conexao(moldes.MOLDE_CLAUDE, "chave-falsa", "modelo-x", "https://ia.exemplo/v1",
                                       transport=_transporte([final]))
        [medida] = medidas
        self.assertEqual((medida.uso.entrada_total, medida.uso.saida), (9, 4))


MOLDE_VETOR = {
    "pedido": {
        "metodo": "POST", "caminho": "/embeddings",
        "cabecalhos": {"Authorization": "Bearer {chave}"},
        "corpo": {"model": "{{modelo}}", "input": "{{textos}}"},
    },
    "resposta": {"vetores": "data[*].embedding", "uso": {"entrada": "usage.prompt_tokens"}},
    "lote_maximo": 1,
}


class EmbeddingsAnotamTests(unittest.TestCase):
    def test_molde_de_vetores_aceita_uso(self):
        embedding_template.validar_molde(copy.deepcopy(MOLDE_VETOR))

    def test_molde_de_vetores_recusa_uso_invalido(self):
        molde = copy.deepcopy(MOLDE_VETOR)
        molde["resposta"]["uso"] = {"entrada": "usage..[x"}
        with self.assertRaises(moldes.MoldeInvalido):
            embedding_template.validar_molde(molde)

    def test_cada_lote_anota_so_a_entrada(self):
        respostas = [
            {"data": [{"embedding": [0.1, 0.2]}], "usage": {"prompt_tokens": 5}},
            {"data": [{"embedding": [0.3, 0.4]}], "usage": {"prompt_tokens": 7}},
        ]
        medidas, gravando = _coletando()
        with gravando:
            vetores = embedding_provider.gerar_vetores(
                embedding_template.validar_molde(copy.deepcopy(MOLDE_VETOR)), "chave-falsa", "vetor-1",
                "https://ia.exemplo/v1", ["a", "b"], tipo="documento", transport=_transporte(respostas),
            )
        self.assertEqual(len(vetores), 2)
        self.assertEqual([(m.uso.entrada_total, m.origem) for m in medidas], [(5, "medido"), (7, "medido")])
        self.assertEqual({m.modelo_usado for m in medidas}, {"vetor-1"})

    def test_sem_uso_no_molde_estima_so_pelo_pedido(self):
        molde = copy.deepcopy(MOLDE_VETOR)
        molde["resposta"].pop("uso")
        respostas = [{"data": [{"embedding": [0.1] * 400}]}]
        medidas, gravando = _coletando()
        with gravando:
            embedding_provider.gerar_vetores(
                embedding_template.validar_molde(molde), "chave-falsa", "vetor-1", "https://ia.exemplo/v1",
                ["abc"], tipo="documento", transport=_transporte(respostas),
            )
        [medida] = medidas
        self.assertEqual(medida.origem, "estimado")
        # Os vetores da resposta não viram "tokens de saída".
        self.assertEqual(medida.uso.saida, 0)


class TiposGravadosTests(unittest.TestCase):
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

    def _linhas(self):
        self.db.expire_all()
        return self.db.query(BaboonAiUsage).order_by(BaboonAiUsage.id).all()

    @staticmethod
    def _anota(*_args, **kwargs):
        usage.anotar(usage.Uso(entrada_total=2, entrada_sem_cache=2, saida=1), modelo_pedido="m",
                     modelo_usado="m", conserto=False, enviado={}, recebido={})

    def test_teste_de_provedor_grava_tipo_teste_conexao(self):
        with mock.patch.object(service.ai_provider, "testar_conexao", self._anota), \
                mock.patch.object(service.ai_remote, "criar_transporte", return_value=None):
            service.testar_provedor(self.db, self.admin, self.provedor.id)
        [linha] = self._linhas()
        self.assertEqual((linha.kind, linha.provider_id, linha.run_id), ("teste_conexao", self.provedor.id, None))

    def test_vetores_da_base_gravam_tipo_embeddings(self):
        usado = types.SimpleNamespace(template={}, api_key="chave-falsa", base_url="https://ia.exemplo/v1")
        with mock.patch.object(knowledge_vectors.embedding_provider, "gerar_vetores",
                               side_effect=lambda *a, **k: (self._anota(), [[0.1]])[1]):
            knowledge_vectors._gerar(self.db, self.provedor, usado, "vetor-1", ["a"], None)
        [linha] = self._linhas()
        self.assertEqual((linha.kind, linha.provider_id), ("embeddings", self.provedor.id))

    def test_sessao_grava_conversa_do_agente_e_passa_o_fixo_estrito(self):
        sessao_linha = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Sessao", model="modelo-sessao", api_key="chave-falsa",
            base_url="https://provedor.exemplo/v1", template=moldes.molde_pronto("openai_agents"),
        )
        agente = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Agente sessão", description=None,
            instructions="Responda.", provider_id=sessao_linha.id, role_ids=[self.ti.id], source_ids=[],
            ai_device_ids=[base.MAQUINA],
        )
        service.publicar_assistente(self.db, self.admin, agente.id, True)
        pedidos = []

        def perguntar(**kwargs):
            pedidos.append(kwargs)
            self._anota()
            return sessao.Rodada(text="Oi.", model="modelo-sessao", imagens=[], aprovacao=None,
                                 estado={"guardados": {"sessao": "s1"}})

        with mock.patch.object(service.provider_session, "perguntar", perguntar), \
                mock.patch.object(service.provider_session, "encerrar", lambda **_: None):
            service.enviar_pergunta(self.db, self.admin, assistant_id=agente.id, conversation_id=None,
                                    question="Oi?")
        self.assertIs(pedidos[0]["estrito"], False)
        [linha] = self._linhas()
        self.assertEqual((linha.kind, linha.assistant_id, linha.provider_id),
                         ("conversa", agente.id, sessao_linha.id))


if __name__ == "__main__":
    unittest.main()
