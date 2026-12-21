"""Conhecimento: busca por significado (embeddings) e bancos de vetores.

- Provedor de IA ganha "uso": conversa (o de sempre) ou embeddings.
  Um provedor de embeddings nunca responde num agente, e o de conversa
  nunca prepara vetores.
- O molde de embeddings é livre (JSON), como o de conversa.
- Cada base escolhe provedor, modelo e banco de vetores.

Tudo com banco SQLite em memória e valores falsos.
"""

import json
import os
import unittest
from unittest import mock

import httpx2
import test_baboon_knowledge as kb
import test_baboon_knowledge_api as kb_api

from baboon import ai_provider
from baboon import assistants_service as service
from baboon import embedding_provider
from baboon import embedding_template as molde_vetor
from baboon import knowledge_service as conhecimento
from baboon import vector_stores
from baboon.assistants_service import AssistantServiceError
from baboon.provider_template import MoldeInvalido
from models import BaboonKnowledgeDocument, BaboonVectorCleanup


def molde_embeddings(**mudancas) -> dict:
    molde = {
        "pedido": {
            "metodo": "POST",
            "caminho": "/embeddings",
            "cabecalhos": {"Authorization": "Bearer {chave}"},
            "corpo": {"model": "{{modelo}}", "input": "{{textos}}", "dimensions": "{{dimensoes}}"},
        },
        "resposta": {"vetores": "data[*].embedding", "erro_mensagem": "error.message"},
        "lote_maximo": 100,
    }
    molde.update(mudancas)
    return molde


class MoldeDeEmbeddingsTests(unittest.TestCase):
    def test_molde_valido_passa(self):
        molde = molde_embeddings()
        self.assertIs(molde_vetor.validar_molde(molde), molde)

    def test_corpo_sem_textos_e_recusado(self):
        molde = molde_embeddings()
        molde["pedido"]["corpo"] = {"model": "{{modelo}}"}
        with self.assertRaisesRegex(MoldeInvalido, "textos"):
            molde_vetor.validar_molde(molde)

    def test_chave_no_caminho_antes_da_interrogacao_e_recusada(self):
        molde = molde_embeddings()
        molde["pedido"]["caminho"] = "/{chave}/embeddings"
        with self.assertRaises(MoldeInvalido):
            molde_vetor.validar_molde(molde)

    def test_lote_fora_da_faixa_e_recusado(self):
        for lote in (0, 5000, "10"):
            with self.subTest(lote=lote), self.assertRaisesRegex(MoldeInvalido, "lote_maximo"):
                molde_vetor.validar_molde(molde_embeddings(lote_maximo=lote))

    def test_resposta_sem_vetores_e_recusada(self):
        with self.assertRaisesRegex(MoldeInvalido, "vetores"):
            molde_vetor.validar_molde(molde_embeddings(resposta={"erro_mensagem": "error.message"}))

    def test_campo_desconhecido_e_recusado(self):
        with self.assertRaisesRegex(MoldeInvalido, "inventado"):
            molde_vetor.validar_molde(molde_embeddings(inventado=1))

    def test_item_por_texto_estilo_gemini(self):
        molde = molde_embeddings()
        molde["pedido"]["corpo"] = {"requests": "{{textos}}"}
        molde["pedido"]["item"] = {
            "model": "{{modelo}}",
            "content": {"parts": [{"text": "{{texto}}"}]},
            "taskType": "{{tipo}}",
        }
        molde["tipos"] = {"documento": "RETRIEVAL_DOCUMENT", "pergunta": "RETRIEVAL_QUERY"}
        self.assertIs(molde_vetor.validar_molde(molde), molde)

    def test_item_sem_texto_e_recusado(self):
        molde = molde_embeddings()
        molde["pedido"]["item"] = {"model": "{{modelo}}"}
        with self.assertRaisesRegex(MoldeInvalido, "texto"):
            molde_vetor.validar_molde(molde)

    def test_montar_pedido_com_lista_de_textos(self):
        corpo = molde_vetor.montar_corpo(molde_embeddings(), modelo="m-1", textos=["a", "b"], tipo="documento", dimensoes=None)
        self.assertEqual(corpo, {"model": "m-1", "input": ["a", "b"]})

    def test_montar_pedido_com_item_por_texto(self):
        molde = molde_embeddings()
        molde["pedido"]["corpo"] = {"requests": "{{textos}}"}
        molde["pedido"]["item"] = {"model": "{{modelo}}", "content": {"parts": [{"text": "{{texto}}"}]}, "taskType": "{{tipo}}"}
        molde["tipos"] = {"documento": "RETRIEVAL_DOCUMENT", "pergunta": "RETRIEVAL_QUERY"}
        corpo = molde_vetor.montar_corpo(molde, modelo="models/m-2", textos=["oi"], tipo="pergunta", dimensoes=None)
        self.assertEqual(
            corpo,
            {"requests": [{"model": "models/m-2", "content": {"parts": [{"text": "oi"}]}, "taskType": "RETRIEVAL_QUERY"}]},
        )

    def test_ler_vetores_confere_quantidade_e_numeros(self):
        molde = molde_embeddings()
        resposta = {"data": [{"embedding": [0.1, 0.2]}, {"embedding": [0.3, 0.4]}]}
        self.assertEqual(molde_vetor.ler_vetores(molde, resposta, esperados=2), [[0.1, 0.2], [0.3, 0.4]])
        with self.assertRaisesRegex(ValueError, "2"):
            molde_vetor.ler_vetores(molde, resposta, esperados=3)
        with self.assertRaises(ValueError):
            molde_vetor.ler_vetores(molde, {"data": [{"embedding": ["x"]}]}, esperados=1)
        with self.assertRaises(ValueError):
            molde_vetor.ler_vetores(molde, {"data": [{"embedding": [0.1]}, {"embedding": [0.1, 0.2]}]}, esperados=2)


class ProvedorDeEmbeddingsTests(kb._Base):
    def _provedor_embeddings(self, nome="Vetores", **extra):
        return service.salvar_provedor(
            self.db, self.admin, provider_id=None, name=nome, model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=molde_embeddings(), purpose="embeddings", **extra,
        )

    def test_provedor_novo_e_de_conversa_por_padrao(self):
        self.assertEqual(self.provedor.purpose, "conversa")
        self.assertEqual(service.serializar_provedor(self.provedor)["purpose"], "conversa")

    def test_salva_provedor_de_embeddings(self):
        provedor = self._provedor_embeddings()
        self.assertEqual(provedor.purpose, "embeddings")
        self.assertFalse(provedor.acts)
        self.assertEqual(service.serializar_provedor(provedor)["purpose"], "embeddings")

    def test_embeddings_nunca_age(self):
        provedor = self._provedor_embeddings(acts=True)
        self.assertFalse(provedor.acts)

    def test_uso_invalido_e_recusado(self):
        with self.assertRaises(AssistantServiceError) as erro:
            service.salvar_provedor(
                self.db, self.admin, provider_id=None, name="Y", model="m", api_key="k-falsa",
                base_url="https://emb.exemplo.test/v1", template=molde_embeddings(), purpose="outro",
            )
        self.assertEqual(erro.exception.status_code, 422)

    def test_molde_de_conversa_nao_serve_para_embeddings(self):
        with self.assertRaises(AssistantServiceError) as erro:
            service.salvar_provedor(
                self.db, self.admin, provider_id=None, name="Errado", model="m", api_key="k-falsa",
                base_url="https://emb.exemplo.test/v1", template=self.provedor.template, purpose="embeddings",
            )
        self.assertEqual(erro.exception.status_code, 422)

    def test_agente_recusa_provedor_de_embeddings(self):
        provedor = self._provedor_embeddings()
        with self.assertRaises(AssistantServiceError) as erro:
            service.salvar_assistente(
                self.db, self.admin, assistant_id=None, name="Outro", description=None,
                instructions="x", provider_id=provedor.id, role_ids=[self.rh.id], source_ids=[],
            )
        self.assertEqual(erro.exception.status_code, 422)

    def test_nao_muda_uso_de_provedor_que_um_agente_usa(self):
        with self.assertRaises(AssistantServiceError) as erro:
            service.salvar_provedor(
                self.db, self.admin, provider_id=self.provedor.id, name=self.provedor.name, model="emb-1",
                api_key=None, base_url="https://emb.exemplo.test/v1", template=molde_embeddings(),
                purpose="embeddings",
            )
        self.assertEqual(erro.exception.status_code, 409)
        self.assertIn("Assistente RH", erro.exception.message)

    def test_omitir_uso_mantem_o_atual(self):
        provedor = self._provedor_embeddings()
        mesmo = service.salvar_provedor(
            self.db, self.admin, provider_id=provedor.id, name="Vetores 2", model="emb-falso-2",
            api_key=None, base_url="https://emb.exemplo.test/v1", template=molde_embeddings(),
        )
        self.assertEqual(mesmo.purpose, "embeddings")

    def test_lista_para_o_agente_so_tem_conversa(self):
        self._provedor_embeddings()
        nomes = [p.name for p in service.listar_provedores(self.db, purpose="conversa")]
        self.assertEqual(nomes, ["Claude"])
        nomes = [p.name for p in service.listar_provedores(self.db, purpose="embeddings")]
        self.assertEqual(nomes, ["Vetores"])

    def test_moldes_prontos_dizem_o_uso(self):
        usos = {m["id"]: m["purpose"] for m in service.moldes_prontos()}
        self.assertEqual(usos["claude"], "conversa")


def _lion_com_banco_de_vetores_falso(teste):
    """O banco do Lion só fica disponível com a variável: aqui, valor falso."""

    patch = mock.patch.dict(
        os.environ, {vector_stores.ENV_DO_LION: "postgresql://savannaz@127.0.0.1:1/savannaz_vetores_falso"}
    )
    patch.start()
    teste.addCleanup(patch.stop)


class BaseComSignificadoTests(kb._Base):
    def setUp(self):
        super().setUp()
        _lion_com_banco_de_vetores_falso(self)
        self.emb = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Vetores", model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=molde_embeddings(), purpose="embeddings",
        )
        self.banco = conhecimento.banco_padrao(self.db)

    def _base(self, **extra):
        return conhecimento.salvar_base(
            self.db, self.admin, base_id=None, name=extra.pop("name", "Normas"), description=None,
            chunk_size=800, chunk_overlap=100, top_k=5, roles=[(self.rh.id, "ler")], **extra,
        )

    def test_banco_padrao_e_o_do_lion(self):
        self.assertEqual(self.banco.kind, "lion")

    def test_base_nova_sem_significado(self):
        base = self._base()
        self.assertFalse(base.semantic_enabled)
        self.assertIsNone(base.embedding_provider_id)

    def test_liga_significado_com_provedor_modelo_e_banco(self):
        base = self._base(
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )
        self.assertTrue(base.semantic_enabled)
        self.assertEqual(base.vector_generation, 1)

    def test_ligar_sem_provedor_e_recusado(self):
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(semantic_enabled=True, embedding_model="m", vector_store_id=self.banco.id)
        self.assertEqual(erro.exception.status_code, 422)

    def test_provedor_de_conversa_nao_serve_na_base(self):
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(
                semantic_enabled=True, embedding_provider_id=self.provedor.id,
                embedding_model="m", vector_store_id=self.banco.id,
            )
        self.assertEqual(erro.exception.status_code, 422)

    def test_trocar_modelo_refaz_vetores(self):
        base = self._base(
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )
        base = conhecimento.salvar_base(
            self.db, self.admin, base_id=base.id, name="Normas", description=None,
            chunk_size=800, chunk_overlap=100, top_k=5, roles=[(self.rh.id, "ler")],
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-2", vector_store_id=self.banco.id,
        )
        self.assertEqual(base.vector_generation, 2)

    def test_excluir_provedor_usado_por_base_e_recusado(self):
        self._base(
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )
        with self.assertRaises(AssistantServiceError) as erro:
            service.excluir_provedor(self.db, self.admin, self.emb.id)
        self.assertEqual(erro.exception.status_code, 409)
        self.assertIn("Normas", erro.exception.message)

    def test_nao_muda_uso_de_provedor_que_uma_base_usa(self):
        self._base(
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )
        with self.assertRaises(AssistantServiceError) as erro:
            service.salvar_provedor(
                self.db, self.admin, provider_id=self.emb.id, name="Vetores", model="m",
                api_key=None, base_url="https://emb.exemplo.test/v1", template=self.provedor.template,
                purpose="conversa",
            )
        self.assertEqual(erro.exception.status_code, 409)
        self.assertIn("Normas", erro.exception.message)

    def _ligada(self):
        return self._base(
            semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )

    def _salvar(self, base, **extra):
        return conhecimento.salvar_base(
            self.db, self.admin, base_id=base.id, name=base.name, description=None,
            chunk_size=800, chunk_overlap=100, top_k=5, roles=[(self.rh.id, "ler")], **extra,
        )

    def _limpezas(self):
        return [(l.vector_store_id, l.collection) for l in self.db.query(BaboonVectorCleanup).all()]

    def test_omitir_significado_mantem_o_atual(self):
        base = self._salvar(self._ligada())
        self.assertTrue(base.semantic_enabled)
        self.assertEqual(base.vector_generation, 1)
        self.assertEqual(self._limpezas(), [])

    def test_trocar_modelo_manda_colecao_antiga_para_limpeza(self):
        base = self._ligada()
        self._salvar(
            base, semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-2", vector_store_id=self.banco.id,
        )
        self.assertEqual(self._limpezas(), [(self.banco.id, conhecimento.nome_da_colecao(base.id, 1))])

    def test_desligar_limpa_vetores_e_documentos_ficam_desligados(self):
        base = self._ligada()
        doc = BaboonKnowledgeDocument(
            base_id=base.id, kind="arquivo", title="a.txt", status="pronta", vector_status="pronta",
            created_by_user_id=self.admin.id,
        )
        self.db.add(doc)
        self.db.commit()
        base = self._salvar(base, semantic_enabled=False)
        self.assertFalse(base.semantic_enabled)
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "desligada")
        self.assertEqual(self._limpezas(), [(self.banco.id, conhecimento.nome_da_colecao(base.id, 1))])

    def test_ligar_poe_documentos_prontos_na_fila_de_vetores(self):
        base = self._base()
        doc = BaboonKnowledgeDocument(
            base_id=base.id, kind="arquivo", title="a.txt", status="pronta", created_by_user_id=self.admin.id,
        )
        self.db.add(doc)
        self.db.commit()
        self._salvar(
            base, semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model="emb-falso-1", vector_store_id=self.banco.id,
        )
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "pendente")

    def test_modelo_invalido_e_recusado(self):
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(
                semantic_enabled=True, embedding_provider_id=self.emb.id,
                embedding_model="tem espaço", vector_store_id=self.banco.id,
            )
        self.assertEqual(erro.exception.status_code, 422)

    def test_excluir_base_manda_colecao_para_limpeza(self):
        base = self._ligada()
        conhecimento.excluir_base(self.db, self.admin, base.id)
        self.assertEqual(self._limpezas(), [(self.banco.id, conhecimento.nome_da_colecao(base.id, 1))])

    def test_nome_da_colecao(self):
        self.assertEqual(conhecimento.nome_da_colecao(7, 3), "savannaz_kb_7_v3")



def _transporte_de_vetores(pedidos: list, *, dimensoes=3, status=200, corpo=None):
    def responder(request):
        dados = json.loads(request.content or b"{}")
        pedidos.append({"url": str(request.url), "headers": dict(request.headers), "corpo": dados})
        if corpo is not None:
            return httpx2.Response(status, json=corpo)
        textos = dados.get("input") or []
        return httpx2.Response(
            status, json={"data": [{"embedding": [0.1 * (i + 1)] * dimensoes} for i, _ in enumerate(textos)]}
        )

    return httpx2.MockTransport(responder)


class GerarVetoresTests(unittest.TestCase):
    def test_divide_em_lotes_e_mantem_a_ordem(self):
        pedidos: list = []
        vetores = embedding_provider.gerar_vetores(
            molde_embeddings(lote_maximo=2), "chave-falsa-123", "emb-1", "https://emb.exemplo.test/v1",
            ["a", "b", "c"], tipo="documento", transport=_transporte_de_vetores(pedidos),
        )
        self.assertEqual(len(pedidos), 2)
        self.assertEqual([p["corpo"]["input"] for p in pedidos], [["a", "b"], ["c"]])
        self.assertEqual(len(vetores), 3)
        self.assertEqual(pedidos[0]["url"], "https://emb.exemplo.test/v1/embeddings")
        self.assertEqual(pedidos[0]["headers"]["authorization"], "Bearer chave-falsa-123")
        self.assertNotIn("dimensions", pedidos[0]["corpo"])

    def test_resposta_fora_do_molde_vira_erro_do_provedor(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            embedding_provider.gerar_vetores(
                molde_embeddings(), "chave-falsa-123", "emb-1", "https://emb.exemplo.test/v1", ["a"],
                tipo="documento", transport=_transporte_de_vetores([], corpo={"outra": 1}),
            )
        self.assertEqual(erro.exception.code, "molde_sem_vetores")
        self.assertEqual(erro.exception.detalhe, "resposta.vetores")

    def test_chave_recusada(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            embedding_provider.gerar_vetores(
                molde_embeddings(), "chave-falsa-123", "emb-1", "https://emb.exemplo.test/v1", ["a"],
                tipo="documento", transport=_transporte_de_vetores([], status=401, corpo={"error": {"message": "x"}}),
            )
        self.assertEqual(erro.exception.code, "chave_invalida")

    def test_lista_vazia_nao_chama_o_provedor(self):
        pedidos: list = []
        self.assertEqual(
            embedding_provider.gerar_vetores(
                molde_embeddings(), "k-falsa", "emb-1", "https://emb.exemplo.test/v1", [],
                tipo="documento", transport=_transporte_de_vetores(pedidos),
            ),
            [],
        )
        self.assertEqual(pedidos, [])

    def test_lote_respeita_o_tamanho_maximo_da_resposta(self):
        # 3072 números por vetor dão ~74 KB por texto: com 200 KB de limite,
        # cabem 2 por pedido mesmo com lote_maximo 100.
        pedidos: list = []
        vetores = embedding_provider.gerar_vetores(
            molde_embeddings(), "k-falsa", "emb-1", "https://emb.exemplo.test/v1", [f"t{i}" for i in range(5)],
            tipo="documento", dimensoes=3072, transport=_transporte_de_vetores(pedidos, dimensoes=3072),
            max_bytes=200_000,
        )
        self.assertEqual(len(vetores), 5)
        self.assertEqual([len(p["corpo"]["input"]) for p in pedidos], [2, 2, 1])

    def test_sem_dimensoes_o_primeiro_lote_e_pequeno_e_os_outros_usam_o_real(self):
        pedidos: list = []
        vetores = embedding_provider.gerar_vetores(
            molde_embeddings(), "k-falsa", "emb-1", "https://emb.exemplo.test/v1", [f"t{i}" for i in range(300)],
            tipo="documento", transport=_transporte_de_vetores(pedidos, dimensoes=8),
            max_bytes=1_000_000,
        )
        self.assertEqual(len(vetores), 300)
        tamanhos = [len(p["corpo"]["input"]) for p in pedidos]
        self.assertLess(tamanhos[0], 100)
        self.assertEqual(tamanhos[1], 100)

    def test_lote_respeita_o_tamanho_maximo_do_pedido(self):
        pedidos: list = []
        texto = "x" * 400_000
        embedding_provider.gerar_vetores(
            molde_embeddings(), "k-falsa", "emb-1", "https://emb.exemplo.test/v1", [texto] * 5,
            tipo="documento", transport=_transporte_de_vetores(pedidos),
        )
        for pedido in pedidos:
            self.assertLess(len(json.dumps(pedido["corpo"])), embedding_provider.MAX_PEDIDO_BYTES)
        self.assertGreater(len(pedidos), 1)

    def test_resposta_grande_passa_quando_o_limite_permite(self):
        pedidos: list = []
        vetores = embedding_provider.gerar_vetores(
            molde_embeddings(lote_maximo=100), "k-falsa", "emb-1", "https://emb.exemplo.test/v1",
            [f"t{i}" for i in range(100)], tipo="documento", dimensoes=3072,
            transport=_transporte_de_vetores(pedidos, dimensoes=3072), max_bytes=12 * 1024 * 1024,
        )
        self.assertEqual(len(vetores), 100)
        self.assertEqual(len(pedidos), 1)


class TestarProvedorDeEmbeddingsTests(kb._Base):
    def setUp(self):
        super().setUp()
        self.vetores = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Vetores", model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=molde_embeddings(), purpose="embeddings",
        )

    def test_testar_gera_um_vetor_e_devolve_o_tamanho(self):
        pedidos: list = []
        with mock.patch.object(
            service.ai_remote, "criar_transporte", lambda db, *a, **k: _transporte_de_vetores(pedidos, dimensoes=5)
        ), mock.patch.object(service.ai_provider, "testar_conexao") as conversa:
            resultado = service.testar_provedor(self.db, self.admin, self.vetores.id)
        conversa.assert_not_called()
        self.assertEqual(len(pedidos), 1)
        self.assertEqual(pedidos[0]["corpo"]["model"], "emb-falso-1")
        self.assertEqual(resultado, {
            "dimensions": 5, "model_requested": "emb-falso-1", "model_used": "emb-falso-1",
        })

    def test_testar_com_falha_mostra_mensagem_do_molde(self):
        with mock.patch.object(
            service.ai_remote, "criar_transporte", lambda db, *a, **k: _transporte_de_vetores([], corpo={"x": 1})
        ), self.assertRaises(AssistantServiceError) as erro:
            service.testar_provedor(self.db, self.admin, self.vetores.id)
        self.assertEqual(erro.exception.status_code, 502)
        self.assertIn("resposta.vetores", erro.exception.message)



class SignificadoApiTests(kb_api._Api):
    def setUp(self):
        super().setUp()
        _lion_com_banco_de_vetores_falso(self)
        self.vetores = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Vetores", model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=molde_embeddings(), purpose="embeddings",
        )

    def test_opcoes_trazem_so_provedores_de_embeddings_e_os_bancos(self):
        resposta = self._como(self.admin).get(f"{kb_api.PREFIXO}/knowledge/semantic-options")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        dados = resposta.json()
        self.assertEqual([p["name"] for p in dados["providers"]], ["Vetores"])
        self.assertEqual([(b["name"], b["kind"]) for b in dados["vector_stores"]], [("Lion (pgvector)", "lion")])
        self.assertNotIn("api_key", dados["providers"][0])
        self.assertNotIn("template", dados["providers"][0])
        self.assertNotIn("base_url", dados["providers"][0])

    def test_quem_so_usa_nao_ve_as_opcoes(self):
        resposta = self._como(self.ana).get(f"{kb_api.PREFIXO}/knowledge/semantic-options")
        self.assertEqual(resposta.status_code, 403)

    def test_liga_significado_pela_rota(self):
        criada = self._criar_base()
        banco = conhecimento.banco_padrao(self.db)
        resposta = self._como(self.admin).put(
            f"{kb_api.PREFIXO}/knowledge/bases/{criada['id']}",
            json={"name": criada["name"], "roles": [], "semantic_enabled": True,
                  "embedding_provider_id": self.vetores.id, "embedding_model": "emb-falso-1",
                  "vector_store_id": banco.id},
        )
        self.assertEqual(resposta.status_code, 200, resposta.text)
        dados = resposta.json()
        self.assertTrue(dados["semantic_enabled"])
        self.assertEqual((dados["embedding_provider_name"], dados["vector_store_name"]), ("Vetores", "Lion (pgvector)"))


if __name__ == "__main__":
    unittest.main()
