"""Conhecimento: cadastro dos bancos de vetores (tela "Bancos de vetores").

- O banco do Lion (pgvector) já vem pronto: só o nome muda e ele não
  pode ser excluído.
- Outro PostgreSQL: endereço sem senha; a senha fica guardada à parte.
- Serviço HTTP (Qdrant, Pinecone...): molde livre, como o do provedor.
- Vários bancos podem ser usados ao mesmo tempo: cada base escolhe o seu.
- Nada de chave, senha ou endereço do banco do Lion sai do servidor.

Tudo com banco SQLite em memória e valores falsos.
"""

import os
import unittest
from unittest import mock

import test_baboon_assistants as base
import test_baboon_embeddings as emb
import test_baboon_knowledge as kb
import test_baboon_knowledge_api as kb_api
import test_baboon_vector_stores as vs

from baboon import assistants_service as service
from baboon import knowledge_service as conhecimento
from baboon import vector_store_service as bancos
from baboon import vector_stores
from baboon.assistants_service import AssistantServiceError
from models import BaboonVectorStore, VaultCredential, VaultField

CHAVE_FALSA = "chave-falsa-do-banco-42"
SENHA_FALSA = "senha-falsa-do-pg-7"
URL_FALSA_DO_LION = "postgresql://savannaz@127.0.0.1:1/savannaz_vetores_falso"


def _lion_configurado(teste):
    """O banco do Lion só fica disponível com a variável: aqui, valor falso."""

    patch = mock.patch.dict(os.environ, {vector_stores.ENV_DO_LION: URL_FALSA_DO_LION})
    patch.start()
    teste.addCleanup(patch.stop)


class _Base(kb._Base):
    def setUp(self):
        super().setUp()
        _lion_configurado(self)
        self.vetores = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Vetores", model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=emb.molde_embeddings(), purpose="embeddings",
        )

    def _http(self, **campos):
        dados = {
            "store_id": None, "name": "Qdrant", "kind": "http", "base_url": "https://qdrant.exemplo.test",
            "template": vs.molde_http(), "api_key": CHAVE_FALSA,
        }
        dados.update(campos)
        return bancos.salvar_banco(self.db, self.admin, **dados)

    def _postgres(self, **campos):
        dados = {
            "store_id": None, "name": "PG do RH", "kind": "postgres",
            "base_url": "postgresql://rh@pg.exemplo.test:5432/vetores", "api_key": SENHA_FALSA,
        }
        dados.update(campos)
        return bancos.salvar_banco(self.db, self.admin, **dados)

    def _erro(self, chamada) -> AssistantServiceError:
        with self.assertRaises(AssistantServiceError) as contexto:
            chamada()
        return contexto.exception

    def _base_com(self, banco, nome="Normas"):
        criada = conhecimento.salvar_base(
            self.db, self.admin, base_id=None, name=nome, description=None,
            chunk_size=1200, chunk_overlap=150, top_k=5, roles=[],
        )
        return conhecimento.salvar_base(
            self.db, self.admin, base_id=criada.id, name=nome, description=None,
            chunk_size=1200, chunk_overlap=150, top_k=5, roles=[], semantic_enabled=True,
            embedding_provider_id=self.vetores.id, embedding_model="emb-falso-1", vector_store_id=banco.id,
        )


class SalvarBancoTests(_Base):
    def test_http_guarda_a_chave_cifrada_e_nunca_devolve(self):
        banco = self._http()
        self.assertEqual(banco.call_via, "maquinas_ia")
        self.assertEqual(
            base._decifrar(banco.api_key_encrypted, f"baboon_vector_store:{banco.id}"), CHAVE_FALSA
        )
        dados = bancos.serializar_banco(self.db, banco)
        self.assertTrue(dados["has_api_key"])
        self.assertTrue(dados["available"])
        self.assertNotIn(CHAVE_FALSA, repr(dados))
        self.assertNotIn("api_key_encrypted", dados)

    def test_http_pode_chamar_direto_do_lion(self):
        self.assertEqual(self._http(call_via="lion").call_via, "lion")

    def test_editar_sem_chave_mantem_a_chave(self):
        banco = self._http()
        guardada = banco.api_key_encrypted
        editado = self._http(store_id=banco.id, name="Qdrant RH", api_key=None)
        self.assertEqual(editado.name, "Qdrant RH")
        self.assertEqual(editado.api_key_encrypted, guardada)

    def test_molde_invalido_e_recusado(self):
        molde = vs.molde_http()
        del molde["operacoes"]["buscar"]
        erro = self._erro(lambda: self._http(template=molde))
        self.assertEqual(erro.status_code, 422)
        self.assertIn("Molde inválido", erro.message)

    def test_endereco_http_invalido_e_recusado(self):
        erro = self._erro(lambda: self._http(base_url="ftp://qdrant.exemplo.test"))
        self.assertEqual(erro.status_code, 422)

    def test_chave_no_endereco_pede_confirmacao(self):
        molde = vs.molde_http(cabecalhos={})
        molde["operacoes"]["testar"]["caminho"] = "/collections?key={chave}"
        erro = self._erro(lambda: self._http(template=molde, key_in_url=True))
        self.assertEqual(erro.status_code, 422)
        self.assertIn("CHAVE NO ENDEREÇO", erro.message)
        banco = self._http(template=molde, key_in_url=True, confirmation="CHAVE NO ENDEREÇO")
        self.assertTrue(banco.key_in_url)

    def test_postgres_sem_senha_no_endereco(self):
        erro = self._erro(lambda: self._postgres(base_url=f"postgresql://rh:{SENHA_FALSA}@pg.exemplo.test/vetores"))
        self.assertEqual(erro.status_code, 422)
        self.assertNotIn(SENHA_FALSA, erro.message)

    def test_postgres_guarda_senha_e_sempre_chama_do_lion(self):
        banco = self._postgres(call_via="maquinas_ia")
        self.assertEqual(banco.call_via, "lion")
        self.assertIsNone(banco.template)
        self.assertEqual(
            base._decifrar(banco.api_key_encrypted, f"baboon_vector_store:{banco.id}"), SENHA_FALSA
        )

    def test_postgres_endereco_invalido(self):
        erro = self._erro(lambda: self._postgres(base_url="postgresql://pg.exemplo.test"))
        self.assertEqual(erro.status_code, 422)

    def test_varios_bancos_juntos_cada_base_usa_o_seu(self):
        lion = conhecimento.banco_padrao(self.db)
        qdrant = self._http()
        pg = self._postgres()
        normas = self._base_com(lion, "Normas")
        fiscal = self._base_com(qdrant, "Fiscal")
        rh = self._base_com(pg, "RH")
        self.assertEqual(
            [normas.vector_store_id, fiscal.vector_store_id, rh.vector_store_id], [lion.id, qdrant.id, pg.id]
        )

    def test_nome_repetido_e_recusado(self):
        self._http()
        erro = self._erro(lambda: self._postgres(name="qdrant"))
        self.assertEqual(erro.status_code, 409)

    def test_nao_cria_outro_banco_do_lion(self):
        erro = self._erro(lambda: self._http(kind="lion"))
        self.assertEqual(erro.status_code, 422)

    def test_banco_do_lion_so_muda_o_nome(self):
        lion = conhecimento.banco_padrao(self.db)
        editado = bancos.salvar_banco(self.db, self.admin, store_id=lion.id, name="Vetores do Lion")
        self.assertEqual((editado.name, editado.kind), ("Vetores do Lion", "lion"))
        erro = self._erro(lambda: bancos.salvar_banco(
            self.db, self.admin, store_id=lion.id, name="X", kind="http",
            base_url="https://qdrant.exemplo.test", template=vs.molde_http(),
        ))
        self.assertEqual(erro.status_code, 422)

    def test_nao_troca_o_tipo_de_um_banco_em_uso(self):
        qdrant = self._http()
        self._base_com(qdrant, "Fiscal")
        erro = self._erro(lambda: self._postgres(store_id=qdrant.id, name="Qdrant"))
        self.assertEqual(erro.status_code, 409)
        self.assertIn("Fiscal", erro.message)

    def test_chave_de_uma_credencial_do_cofre(self):
        agora = service._utcnow()
        credencial = VaultCredential(
            name="Qdrant", scope="automation", credential_type="custom", created_at=agora, updated_at=agora,
        )
        self.db.add(credencial)
        self.db.flush()
        self.db.add(VaultField(
            credential_id=credencial.id, name="api_key", is_secret=True, encryption_version=2,
            value=base._cifrar(CHAVE_FALSA, f"vault_field:{credencial.id}"), created_at=agora, updated_at=agora,
        ))
        self.db.commit()
        banco = self._http(
            api_key=None, key_source="credential", vault_credential_id=credencial.id, vault_field_name="api_key",
        )
        self.assertIsNone(banco.api_key_encrypted)
        dados = bancos.serializar_banco(self.db, banco)
        self.assertEqual((dados["vault_credential_name"], dados["vault_field_name"]), ("Qdrant", "api_key"))
        self.assertTrue(dados["has_api_key"])
        erro = self._erro(lambda: self._http(
            store_id=banco.id, api_key=None, key_source="credential", vault_credential_id=credencial.id,
            vault_field_name="nao_existe",
        ))
        self.assertEqual(erro.status_code, 422)


class ListarEExcluirTests(_Base):
    def test_lista_o_banco_do_lion_primeiro_sem_endereco(self):
        self._http(name="A Qdrant")
        lista = [bancos.serializar_banco(self.db, b) for b in bancos.listar_bancos(self.db)]
        self.assertEqual([b["kind"] for b in lista], ["lion", "http"])
        self.assertIsNone(lista[0]["base_url"])
        self.assertNotIn("savannaz_vetores_falso", repr(lista))

    def test_banco_do_lion_sem_variavel_aparece_indisponivel(self):
        with mock.patch.dict(os.environ, {vector_stores.ENV_DO_LION: ""}):
            dados = bancos.serializar_banco(self.db, conhecimento.banco_padrao(self.db))
        self.assertFalse(dados["available"])
        self.assertIn(vector_stores.ENV_DO_LION, dados["unavailable_reason"])

    def test_mostra_as_bases_que_usam(self):
        qdrant = self._http()
        self._base_com(qdrant, "Fiscal")
        self.assertEqual(bancos.serializar_banco(self.db, qdrant)["bases"], ["Fiscal"])

    def test_nao_exclui_o_banco_do_lion(self):
        lion = conhecimento.banco_padrao(self.db)
        self.assertEqual(self._erro(lambda: bancos.excluir_banco(self.db, self.admin, lion.id)).status_code, 409)

    def test_nao_exclui_banco_em_uso(self):
        qdrant = self._http()
        self._base_com(qdrant, "Fiscal")
        erro = self._erro(lambda: bancos.excluir_banco(self.db, self.admin, qdrant.id))
        self.assertEqual(erro.status_code, 409)
        self.assertIn("Fiscal", erro.message)

    def test_exclui_banco_livre(self):
        qdrant = self._http()
        bancos.excluir_banco(self.db, self.admin, qdrant.id)
        self.assertIsNone(self.db.get(BaboonVectorStore, qdrant.id))

    def test_banco_inexistente_e_404(self):
        self.assertEqual(self._erro(lambda: bancos.excluir_banco(self.db, self.admin, 9999)).status_code, 404)


class _BancoFalso:
    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta
        self.erro = erro

    def testar(self):
        if self.erro:
            raise self.erro
        return self.resposta


class TestarBancoTests(_Base):
    def test_teste_ok_devolve_o_que_o_banco_disse(self):
        qdrant = self._http()
        with mock.patch.object(vector_stores, "abrir", lambda db, store, **k: _BancoFalso("pgvector 1.0.0")):
            self.assertEqual(bancos.testar_banco(self.db, self.admin, qdrant.id), "pgvector 1.0.0")

    def test_teste_com_falha_vira_502_com_a_mensagem(self):
        qdrant = self._http()
        falha = vector_stores.VectorStoreError("chave_invalida", "O banco de vetores recusou a chave.")
        with mock.patch.object(vector_stores, "abrir", lambda db, store, **k: _BancoFalso(erro=falha)):
            erro = self._erro(lambda: bancos.testar_banco(self.db, self.admin, qdrant.id))
        self.assertEqual(erro.status_code, 502)
        self.assertIn("recusou a chave", erro.message)


class DisponibilidadeNaBaseTests(_Base):
    def test_opcoes_dizem_se_cada_banco_esta_disponivel(self):
        with mock.patch.dict(os.environ, {vector_stores.ENV_DO_LION: ""}):
            opcoes = conhecimento.opcoes_de_significado(self.db)
        lion = opcoes["vector_stores"][0]
        self.assertFalse(lion["available"])
        self.assertTrue(lion["unavailable_reason"])

    def test_base_nao_liga_significado_em_banco_indisponivel(self):
        lion = conhecimento.banco_padrao(self.db)
        with mock.patch.dict(os.environ, {vector_stores.ENV_DO_LION: ""}):
            erro = self._erro(lambda: self._base_com(lion))
        self.assertEqual(erro.status_code, 422)
        self.assertIn(vector_stores.ENV_DO_LION, erro.message)


PREFIXO = f"{kb_api.PREFIXO}/admin/vector-stores"


class BancosApiTests(kb_api._Api):
    def setUp(self):
        super().setUp()
        _lion_configurado(self)

    def _novo(self, **campos):
        dados = {
            "name": "Qdrant", "kind": "http", "base_url": "https://qdrant.exemplo.test",
            "template": vs.molde_http(), "api_key": CHAVE_FALSA,
        }
        dados.update(campos)
        return self._como(self.admin).post(PREFIXO, json=dados)

    def test_crud_pela_rota_sem_vazar_a_chave(self):
        criado = self._novo()
        self.assertEqual(criado.status_code, 201, criado.text)
        self.assertNotIn(CHAVE_FALSA, criado.text)
        item = criado.json()
        self.assertTrue(item["has_api_key"])
        lista = self._como(self.admin).get(PREFIXO)
        self.assertEqual([b["kind"] for b in lista.json()], ["lion", "http"])
        self.assertNotIn(CHAVE_FALSA, lista.text)
        editado = self._como(self.admin).put(
            f"{PREFIXO}/{item['id']}", json={"name": "Qdrant RH", "base_url": item["base_url"],
                                             "template": item["template"]},
        )
        self.assertEqual(editado.status_code, 200, editado.text)
        self.assertEqual(editado.json()["name"], "Qdrant RH")
        self.assertEqual(editado.json()["kind"], "http")
        apagado = self._como(self.admin).delete(f"{PREFIXO}/{item['id']}")
        self.assertEqual(apagado.status_code, 200, apagado.text)

    def test_quem_nao_gerencia_nao_mexe(self):
        self.assertEqual(self._como(self.carla).get(PREFIXO).status_code, 403)
        self.assertEqual(self._como(self.ana).post(PREFIXO, json={"name": "x", "kind": "http"}).status_code, 403)

    def test_testar_pela_rota(self):
        item = self._novo().json()
        with mock.patch.object(vector_stores, "abrir", lambda db, store, **k: _BancoFalso("Conectado")):
            resposta = self._como(self.admin).post(f"{PREFIXO}/{item['id']}/test")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn("Conectado", resposta.json()["message"])

    def test_moldes_prontos_pela_rota(self):
        resposta = self._como(self.admin).get(f"{kb_api.PREFIXO}/admin/vector-store-templates")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIsInstance(resposta.json(), list)


if __name__ == "__main__":
    unittest.main()
