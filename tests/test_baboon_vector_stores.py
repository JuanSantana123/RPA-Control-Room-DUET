"""Bancos de vetores do Conhecimento.

- lion: o banco separado do Lion (pgvector), endereço só da configuração
  do servidor (SAVANNAZ_VECTOR_DATABASE_URL);
- postgres: outro PostgreSQL com pgvector;
- http: qualquer serviço (Qdrant, Pinecone, Weaviate...) por molde JSON.

O banco guarda só o id do trecho, o id do documento e o vetor: o texto
fica no banco principal. Os testes com pgvector de verdade só rodam com
SAVANNAZ_TEST_VECTOR_DATABASE_URL apontando para um banco descartável.
"""

import json
import os
import unittest
from unittest import mock

import httpx2

from baboon import vector_store_template as molde_banco
from baboon import vector_stores
from baboon.provider_template import MoldeInvalido
from models import BaboonVectorStore

URL_DE_TESTE = os.environ.get("SAVANNAZ_TEST_VECTOR_DATABASE_URL")
URL_SEM_EXTENSAO = os.environ.get("SAVANNAZ_TEST_VECTOR_NOEXT_URL")


def molde_http(**mudancas) -> dict:
    molde = {
        "cabecalhos": {"api-key": "{chave}"},
        "resposta": {"erro_mensagem": "status.error"},
        "operacoes": {
            "testar": {"metodo": "GET", "caminho": "/collections"},
            "criar_colecao": {
                "metodo": "PUT",
                "caminho": "/collections/{{colecao}}",
                "corpo": {"vectors": {"size": "{{dimensoes}}", "distance": "Cosine"}},
                "status_ok": [409],
            },
            "gravar": {
                "metodo": "PUT",
                "caminho": "/collections/{{colecao}}/points?wait=true",
                "corpo": {"points": "{{pontos}}"},
                "ponto": {"id": "{{id}}", "vector": "{{vetor}}", "payload": {"document_id": "{{documento_id}}"}},
                "lote_maximo": 2,
            },
            "buscar": {
                "metodo": "POST",
                "caminho": "/collections/{{colecao}}/points/search",
                "corpo": {"vector": "{{vetor}}", "limit": "{{limite}}"},
                "resultado": {"lista": "result", "id": "id"},
            },
            "apagar_documento": {
                "metodo": "POST",
                "caminho": "/collections/{{colecao}}/points/delete?wait=true",
                "corpo": {"filter": {"must": [{"key": "document_id", "match": {"value": "{{documento_id}}"}}]}},
            },
            "apagar_colecao": {"metodo": "DELETE", "caminho": "/collections/{{colecao}}", "status_ok": [404]},
        },
    }
    molde.update(mudancas)
    return molde


class MoldeDoBancoTests(unittest.TestCase):
    def test_molde_valido_passa(self):
        molde = molde_http()
        self.assertIs(molde_banco.validar_molde(molde), molde)

    def test_operacao_obrigatoria_faltando_e_recusada(self):
        molde = molde_http()
        del molde["operacoes"]["buscar"]
        with self.assertRaisesRegex(MoldeInvalido, "buscar"):
            molde_banco.validar_molde(molde)

    def test_criar_e_apagar_colecao_sao_opcionais(self):
        molde = molde_http()
        del molde["operacoes"]["criar_colecao"]
        del molde["operacoes"]["apagar_colecao"]
        molde_banco.validar_molde(molde)

    def test_variavel_fora_do_lugar_e_recusada(self):
        molde = molde_http()
        molde["operacoes"]["buscar"]["corpo"]["x"] = "{{pontos}}"
        with self.assertRaisesRegex(MoldeInvalido, "pontos"):
            molde_banco.validar_molde(molde)

    def test_caminho_so_aceita_colecao_e_documento(self):
        molde = molde_http()
        molde["operacoes"]["testar"]["caminho"] = "/x/{{vetor}}"
        with self.assertRaises(MoldeInvalido):
            molde_banco.validar_molde(molde)

    def test_metodo_invalido_e_recusado(self):
        molde = molde_http()
        molde["operacoes"]["testar"]["metodo"] = "TRACE"
        with self.assertRaises(MoldeInvalido):
            molde_banco.validar_molde(molde)

    def test_gravar_precisa_de_ponto_com_vetor(self):
        molde = molde_http()
        molde["operacoes"]["gravar"]["ponto"] = {"id": "{{id}}"}
        with self.assertRaisesRegex(MoldeInvalido, "vetor"):
            molde_banco.validar_molde(molde)

    def test_buscar_precisa_dizer_onde_ler_os_ids(self):
        molde = molde_http()
        del molde["operacoes"]["buscar"]["resultado"]
        with self.assertRaisesRegex(MoldeInvalido, "resultado"):
            molde_banco.validar_molde(molde)

    def test_campo_desconhecido_e_recusado(self):
        with self.assertRaises(MoldeInvalido):
            molde_banco.validar_molde(molde_http(extra=1))

    def test_chave_no_cabecalho_sem_variavel_e_recusada(self):
        molde = molde_http(cabecalhos={"api-key": "fixa-123"})
        with self.assertRaises(MoldeInvalido):
            molde_banco.validar_molde(molde)

    def test_montar_preenche_caminho_codificado_e_corpo(self):
        metodo, caminho, corpo = molde_banco.montar(
            molde_http(), "buscar", {"colecao": "savannaz_kb_1_v1", "vetor": [0.5, 1.0], "limite": 5}
        )
        self.assertEqual(metodo, "POST")
        self.assertEqual(caminho, "/collections/savannaz_kb_1_v1/points/search")
        self.assertEqual(corpo, {"vector": [0.5, 1.0], "limit": 5})

    def test_operacao_sem_corpo(self):
        metodo, caminho, corpo = molde_banco.montar(molde_http(), "testar", {})
        self.assertEqual((metodo, caminho, corpo), ("GET", "/collections", None))

    def test_ler_ids_de_objetos(self):
        resposta = {"result": [{"id": 7, "score": 0.9}, {"id": "3"}, {"id": "nao-e-numero"}]}
        self.assertEqual(molde_banco.ler_ids(molde_http(), resposta), [7, 3])

    def test_ler_ids_quando_a_lista_ja_e_de_ids(self):
        molde = molde_http()
        molde["operacoes"]["buscar"]["resultado"] = {"lista": "ids[0]", "id": ""}
        molde_banco.validar_molde(molde)
        self.assertEqual(molde_banco.ler_ids(molde, {"ids": [["4", "9"]]}), [4, 9])

    def test_moldes_prontos_sao_validos(self):
        for nome in molde_banco.MOLDES_PRONTOS:
            with self.subTest(nome=nome):
                molde_banco.validar_molde(molde_banco.molde_pronto(nome))


def _servico_falso(pedidos: list, *, status=200, respostas=None):
    respostas = respostas or {}

    def responder(request):
        corpo = json.loads(request.content) if request.content else None
        pedidos.append({"metodo": request.method, "url": str(request.url), "corpo": corpo,
                        "headers": dict(request.headers)})
        chave = (request.method, request.url.path)
        if chave in respostas:
            codigo, dados = respostas[chave]
            return httpx2.Response(codigo, json=dados)
        return httpx2.Response(status, json={"result": True})

    return httpx2.MockTransport(responder)


def _banco_http(molde=None, **campos) -> BaboonVectorStore:
    return BaboonVectorStore(
        id=5, name="Qdrant", kind="http", base_url="https://vetores.exemplo.test", template=molde or molde_http(),
        call_via="lion", key_in_url=False, **campos,
    )


class BancoHttpTests(unittest.TestCase):
    def _abrir(self, pedidos, **kwargs):
        with mock.patch.object(vector_stores, "_chave_do_banco", return_value="chave-falsa-999"):
            return vector_stores.abrir(None, _banco_http(), transport=_servico_falso(pedidos, **kwargs))

    def test_gravar_divide_em_lotes_com_put(self):
        pedidos: list = []
        banco = self._abrir(pedidos)
        pontos = [vector_stores.Ponto(chunk_id=i, document_id=10, vetor=[0.1, 0.2]) for i in (1, 2, 3)]
        banco.gravar("savannaz_kb_1_v1", pontos)
        self.assertEqual([p["metodo"] for p in pedidos], ["PUT", "PUT"])
        self.assertEqual(pedidos[0]["url"], "https://vetores.exemplo.test/collections/savannaz_kb_1_v1/points?wait=true")
        self.assertEqual(
            pedidos[0]["corpo"]["points"][0], {"id": 1, "vector": [0.1, 0.2], "payload": {"document_id": 10}}
        )
        self.assertEqual(len(pedidos[1]["corpo"]["points"]), 1)
        self.assertEqual(pedidos[0]["headers"]["api-key"], "chave-falsa-999")

    def test_buscar_devolve_ids_na_ordem(self):
        pedidos: list = []
        caminho = "/collections/savannaz_kb_1_v1/points/search"
        banco = self._abrir(pedidos, respostas={("POST", caminho): (200, {"result": [{"id": 8}, {"id": 2}]})})
        self.assertEqual(banco.buscar("savannaz_kb_1_v1", [0.3, 0.4], 5), [8, 2])

    def test_criar_colecao_que_ja_existe_passa(self):
        pedidos: list = []
        banco = self._abrir(pedidos, respostas={("PUT", "/collections/savannaz_kb_1_v1"): (409, {"status": {"error": "existe"}})})
        banco.criar_colecao("savannaz_kb_1_v1", 2)
        self.assertEqual(pedidos[0]["corpo"], {"vectors": {"size": 2, "distance": "Cosine"}})

    def test_apagar_documento_e_colecao(self):
        pedidos: list = []
        banco = self._abrir(pedidos, respostas={("DELETE", "/collections/savannaz_kb_1_v1"): (404, {})})
        banco.apagar_documento("savannaz_kb_1_v1", 10)
        banco.apagar_colecao("savannaz_kb_1_v1")
        self.assertEqual([p["metodo"] for p in pedidos], ["POST", "DELETE"])
        self.assertIsNone(pedidos[1]["corpo"])

    def test_chave_recusada_vira_erro_claro(self):
        pedidos: list = []
        banco = self._abrir(pedidos, status=401)
        with self.assertRaises(vector_stores.VectorStoreError) as erro:
            banco.testar()
        self.assertEqual(erro.exception.code, "chave_invalida")
        self.assertIn("chave", erro.exception.message)
        self.assertNotIn("chave-falsa-999", erro.exception.message)

    def test_sem_apagar_colecao_no_molde_nao_chama_nada(self):
        molde = molde_http()
        del molde["operacoes"]["apagar_colecao"]
        pedidos: list = []
        with mock.patch.object(vector_stores, "_chave_do_banco", return_value=None):
            banco = vector_stores.abrir(None, _banco_http(molde), transport=_servico_falso(pedidos))
        banco.apagar_colecao("savannaz_kb_1_v1")
        self.assertEqual(pedidos, [])

    def test_nome_de_colecao_invalido_e_recusado(self):
        banco = self._abrir([])
        with self.assertRaises(vector_stores.VectorStoreError):
            banco.apagar_colecao("outra_tabela; drop")


class DisponibilidadeTests(unittest.TestCase):
    def test_lion_sem_endereco_configurado(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            disponivel, motivo = vector_stores.disponibilidade(BaboonVectorStore(kind="lion", name="Lion"))
        self.assertFalse(disponivel)
        self.assertIn("SAVANNAZ_VECTOR_DATABASE_URL", motivo)

    def test_lion_com_endereco_configurado(self):
        with mock.patch.dict(os.environ, {"SAVANNAZ_VECTOR_DATABASE_URL": "postgresql://u:p@127.0.0.1:1/x"}, clear=True):
            self.assertEqual(vector_stores.disponibilidade(BaboonVectorStore(kind="lion", name="Lion")), (True, None))

    def test_lion_com_endereco_que_nao_e_postgres(self):
        with mock.patch.dict(os.environ, {"SAVANNAZ_VECTOR_DATABASE_URL": "sqlite:///x.db"}, clear=True):
            disponivel, motivo = vector_stores.disponibilidade(BaboonVectorStore(kind="lion", name="Lion"))
        self.assertFalse(disponivel)
        self.assertNotIn("x.db", motivo)

    def test_http_com_molde_invalido(self):
        disponivel, motivo = vector_stores.disponibilidade(_banco_http({"operacoes": {}}))
        self.assertFalse(disponivel)
        self.assertTrue(motivo)

    def test_url_do_postgres_leva_a_senha_sem_estar_na_tela(self):
        url = vector_stores._url_do_postgres("postgresql://leitor@db.exemplo.test:5432/vetores", "s3nh@-falsa")
        self.assertEqual(url.password, "s3nh@-falsa")
        self.assertEqual(url.host, "db.exemplo.test")

    def test_url_do_postgres_recusa_outro_esquema(self):
        with self.assertRaises(vector_stores.VectorStoreError):
            vector_stores._url_do_postgres("mysql://leitor@db/x", None)


@unittest.skipUnless(URL_DE_TESTE, "Sem banco descartável com pgvector (SAVANNAZ_TEST_VECTOR_DATABASE_URL).")
class BancoPgvectorTests(unittest.TestCase):
    def setUp(self):
        # Sem clear=True: no Windows o libpq precisa de SYSTEMROOT para abrir
        # a rede. O ambiente já é o mínimo e falso do script de testes.
        self.env = mock.patch.dict(os.environ, {"SAVANNAZ_VECTOR_DATABASE_URL": URL_DE_TESTE})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.banco = vector_stores.abrir(None, BaboonVectorStore(kind="lion", name="Lion"))
        self.colecoes = []

    def tearDown(self):
        for colecao in self.colecoes:
            self.banco.apagar_colecao(colecao)

    def _colecao(self, numero: int) -> str:
        nome = f"savannaz_kb_{900 + numero}_v1"
        self.banco.apagar_colecao(nome)
        self.colecoes.append(nome)
        return nome

    def _indice(self, colecao: str) -> str:
        return self.banco._definicao_do_indice(colecao)

    def test_testar_mostra_a_versao_do_pgvector(self):
        self.assertIn("pgvector", self.banco.testar())

    def test_grava_busca_e_apaga(self):
        colecao = self._colecao(1)
        self.banco.criar_colecao(colecao, 3)
        self.banco.gravar(colecao, [
            vector_stores.Ponto(1, 10, [1.0, 0.0, 0.0]),
            vector_stores.Ponto(2, 10, [0.0, 1.0, 0.0]),
            vector_stores.Ponto(3, 11, [0.9, 0.1, 0.0]),
        ])
        self.assertEqual(self.banco.buscar(colecao, [1.0, 0.0, 0.0], 2), [1, 3])
        self.banco.apagar_documento(colecao, 10)
        self.assertEqual(self.banco.buscar(colecao, [1.0, 0.0, 0.0], 5), [3])

    def test_gravar_de_novo_substitui_o_vetor(self):
        colecao = self._colecao(2)
        self.banco.criar_colecao(colecao, 2)
        self.banco.gravar(colecao, [vector_stores.Ponto(1, 10, [1.0, 0.0])])
        self.banco.gravar(colecao, [vector_stores.Ponto(1, 10, [0.0, 1.0]), vector_stores.Ponto(2, 10, [1.0, 0.0])])
        self.assertEqual(self.banco.buscar(colecao, [1.0, 0.0], 1), [2])

    def test_ate_2000_dimensoes_usa_hnsw_de_vector(self):
        colecao = self._colecao(3)
        self.banco.criar_colecao(colecao, 3)
        self.assertIn("vector_cosine_ops", self._indice(colecao))

    def test_ate_4000_dimensoes_usa_hnsw_de_halfvec(self):
        colecao = self._colecao(4)
        self.banco.criar_colecao(colecao, 3072)
        self.assertIn("halfvec_cosine_ops", self._indice(colecao))
        self.banco.gravar(colecao, [vector_stores.Ponto(1, 10, [0.001] * 3072)])
        self.assertEqual(self.banco.buscar(colecao, [0.001] * 3072, 1), [1])

    def test_acima_de_4000_busca_exata_sem_indice(self):
        colecao = self._colecao(5)
        self.banco.criar_colecao(colecao, 4100)
        self.assertEqual(self._indice(colecao), "")
        self.banco.gravar(colecao, [vector_stores.Ponto(1, 10, [0.5] * 4100)])
        self.assertEqual(self.banco.buscar(colecao, [0.5] * 4100, 1), [1])

    def test_buscar_em_colecao_que_nao_existe_devolve_vazio(self):
        self.assertEqual(self.banco.buscar("savannaz_kb_999999_v1", [1.0], 3), [])

    def test_apagar_o_que_nao_existe_nao_falha(self):
        self.banco.apagar_documento("savannaz_kb_999999_v1", 1)
        self.banco.apagar_colecao("savannaz_kb_999999_v1")

    def test_vetor_com_outro_tamanho_e_recusado(self):
        colecao = self._colecao(6)
        self.banco.criar_colecao(colecao, 3)
        with self.assertRaises(vector_stores.VectorStoreError):
            self.banco.gravar(colecao, [vector_stores.Ponto(1, 10, [1.0, 0.0])])

    def test_nome_invalido_nunca_vira_sql(self):
        with self.assertRaises(vector_stores.VectorStoreError):
            self.banco.criar_colecao('savannaz_kb_1_v1"; DROP TABLE x; --', 3)


@unittest.skipUnless(URL_SEM_EXTENSAO, "Sem banco descartável sem pgvector (SAVANNAZ_TEST_VECTOR_NOEXT_URL).")
class BancoSemPgvectorTests(unittest.TestCase):
    def test_testar_explica_que_falta_o_pgvector(self):
        with mock.patch.dict(os.environ, {"SAVANNAZ_VECTOR_DATABASE_URL": URL_SEM_EXTENSAO}):
            banco = vector_stores.abrir(None, BaboonVectorStore(kind="lion", name="Lion"))
            with self.assertRaises(vector_stores.VectorStoreError) as erro:
                banco.testar()
        self.assertEqual(erro.exception.code, "sem_pgvector")
        self.assertIn("CREATE EXTENSION vector", erro.exception.message)


if __name__ == "__main__":
    unittest.main()
