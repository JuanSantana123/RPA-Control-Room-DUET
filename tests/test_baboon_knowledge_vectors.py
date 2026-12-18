"""Conhecimento: o worker que prepara os vetores, a limpeza e a busca por significado.

- Documento lido numa base com significado ligado fica "pendente" de vetor.
- O worker gera os vetores (provedor de embeddings) e grava no banco de vetores.
- Troca de modelo ou de banco, revogação e exclusão mandam vetores velhos para a limpeza.
- A busca junta palavra e significado (RRF) e confere cada trecho no banco principal.

Tudo com SQLite em memória, banco de vetores falso e provedor falso.
"""

import unittest
from datetime import timedelta
from unittest import mock

from sqlalchemy.orm import sessionmaker

import test_baboon_embeddings as emb
import test_baboon_knowledge as kb

from baboon import assistants_service as service
from baboon import knowledge_processing as processamento
from baboon import knowledge_search as busca
from baboon import knowledge_service as conhecimento
from baboon import knowledge_vectors as vetores
from baboon import knowledge_worker as worker
from baboon import vector_stores
from baboon.assistants_service import _utcnow
from models import BaboonKnowledgeBase, BaboonKnowledgeChunk, BaboonKnowledgeDocument, BaboonVectorCleanup


class BancoFalso:
    """Guarda pontos em memória e anota cada operação."""

    def __init__(self):
        self.colecoes: dict[str, dict] = {}
        self.ops: list[tuple] = []
        self.falha: vector_stores.VectorStoreError | None = None
        self.resposta: list[int] | None = None

    def _talvez_falhar(self):
        if self.falha is not None:
            raise self.falha

    def criar_colecao(self, colecao, dimensoes):
        self._talvez_falhar()
        self.ops.append(("criar", colecao, dimensoes))
        self.colecoes.setdefault(colecao, {"dimensoes": dimensoes, "pontos": {}})

    def gravar(self, colecao, pontos):
        self._talvez_falhar()
        self.ops.append(("gravar", colecao, sorted(p.chunk_id for p in pontos)))
        if colecao not in self.colecoes:
            raise vector_stores.VectorStoreError("sem_colecao", "A coleção não existe.")
        for ponto in pontos:
            self.colecoes[colecao]["pontos"][ponto.chunk_id] = ponto

    def buscar(self, colecao, vetor, limite):
        self._talvez_falhar()
        self.ops.append(("buscar", colecao, limite))
        if self.resposta is not None:
            return list(self.resposta)[:limite]
        return sorted(self.colecoes.get(colecao, {}).get("pontos", {}))[:limite]

    def apagar_documento(self, colecao, document_id):
        self._talvez_falhar()
        self.ops.append(("apagar_documento", colecao, document_id))
        pontos = self.colecoes.get(colecao, {}).get("pontos", {})
        for chunk_id in [c for c, p in pontos.items() if p.document_id == document_id]:
            del pontos[chunk_id]

    def apagar_colecao(self, colecao):
        self._talvez_falhar()
        self.ops.append(("apagar_colecao", colecao))
        self.colecoes.pop(colecao, None)


class _ComVetores(kb._Base):
    def setUp(self):
        super().setUp()
        emb._lion_com_banco_de_vetores_falso(self)
        self.emb = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Vetores", model="emb-falso-1",
            api_key="chave-falsa-123", base_url="https://emb.exemplo.test/v1",
            template=emb.molde_embeddings(), purpose="embeddings",
        )
        self.banco = conhecimento.banco_padrao(self.db)
        self.falso = BancoFalso()
        abrir = mock.patch.object(vector_stores, "abrir", lambda db, store, transport=None: self.falso)
        abrir.start()
        self.addCleanup(abrir.stop)
        self.pedidos: list = []
        self.dimensoes = 3
        transporte = mock.patch(
            "baboon.ai_remote.criar_transporte",
            lambda db, *a, **k: emb._transporte_de_vetores(self.pedidos, dimensoes=self.dimensoes),
        )
        transporte.start()
        self.addCleanup(transporte.stop)
        acordar = mock.patch("baboon.knowledge_worker.acordar_worker_conhecimento")
        acordar.start()
        self.addCleanup(acordar.stop)

    def _ligada(self, nome="Normas", modelo="emb-falso-1", **campos):
        return self._base(
            nome=nome, semantic_enabled=True, embedding_provider_id=self.emb.id,
            embedding_model=modelo, vector_store_id=self.banco.id, **campos,
        )

    def _salvar(self, base, **campos):
        dados = {
            "name": base.name, "description": None, "chunk_size": base.chunk_size,
            "chunk_overlap": base.chunk_overlap, "top_k": base.top_k, "roles": [(self.rh.id, "ler")],
        }
        dados.update(campos)
        return conhecimento.salvar_base(self.db, self.admin, base_id=base.id, **dados)

    def _lido(self, base, nome="ferias.txt", texto="Férias: 30 dias corridos por ano."):
        doc = conhecimento.adicionar_arquivo(self.db, self.admin, base.id, nome, texto.encode())
        self.assertTrue(processamento.processar_proximo(self.db))
        self.db.refresh(doc)
        return doc

    def _rodada(self):
        return vetores.processar_vetores(self.db)

    def _limpezas(self):
        return self.db.query(BaboonVectorCleanup).order_by(BaboonVectorCleanup.id).all()


class FilaDeVetoresTests(_ComVetores):
    def test_documento_lido_com_significado_fica_pendente(self):
        doc = self._lido(self._ligada())
        self.assertEqual(doc.status, "pronta")
        self.assertEqual(doc.vector_status, "pendente")

    def test_documento_lido_sem_significado_fica_desligado(self):
        doc = self._lido(self._base(nome="Sem"))
        self.assertEqual(doc.vector_status, "desligada")

    def test_documento_que_falha_na_leitura_fica_desligado(self):
        base = self._ligada()
        doc = conhecimento.adicionar_arquivo(self.db, self.admin, base.id, "vazio.txt", b"   ")
        processamento.processar_proximo(self.db)
        self.db.refresh(doc)
        self.assertEqual(doc.status, "falha")
        self.assertEqual(doc.vector_status, "desligada")

    def test_reler_documento_zera_as_tentativas_de_vetor(self):
        base = self._ligada()
        doc = self._lido(base)
        doc.vector_status, doc.vector_attempts = "falha", 3
        self.db.commit()
        conhecimento.reprocessar_documento(self.db, self.admin, doc.id)
        processamento.processar_proximo(self.db)
        self.db.refresh(doc)
        self.assertEqual((doc.vector_status, doc.vector_attempts), ("pendente", 0))


class GravarVetoresTests(_ComVetores):
    def test_rodada_grava_um_vetor_por_trecho(self):
        base = self._ligada()
        doc = self._lido(base)
        self.assertEqual(self._rodada(), 1)
        self.db.refresh(doc)
        self.db.refresh(base)
        self.assertEqual(doc.vector_status, "pronta")
        self.assertEqual(base.embedding_dimensions, 3)
        colecao = conhecimento.nome_da_colecao(base.id, base.vector_generation)
        trechos = [c.id for c in self.db.query(BaboonKnowledgeChunk).filter_by(document_id=doc.id)]
        self.assertEqual(sorted(self.falso.colecoes[colecao]["pontos"]), sorted(trechos))
        self.assertEqual(self.pedidos[0]["corpo"]["model"], "emb-falso-1")

    def test_apaga_os_vetores_velhos_do_documento_antes_de_gravar(self):
        base = self._ligada()
        doc = self._lido(base)
        self._rodada()
        conhecimento.reprocessar_documento(self.db, self.admin, doc.id)
        processamento.processar_proximo(self.db)
        self.falso.ops.clear()
        self._rodada()
        tipos = [op[0] for op in self.falso.ops]
        self.assertLess(tipos.index("apagar_documento"), tipos.index("gravar"))
        colecao = conhecimento.nome_da_colecao(base.id, base.vector_generation)
        trechos = [c.id for c in self.db.query(BaboonKnowledgeChunk).filter_by(document_id=doc.id)]
        self.assertEqual(sorted(self.falso.colecoes[colecao]["pontos"]), sorted(trechos))

    def test_sem_nada_pendente_a_rodada_nao_chama_o_provedor(self):
        self._lido(self._base(nome="Sem"))
        self.assertEqual(self._rodada(), 0)
        self.assertEqual(self.pedidos, [])

    def test_dimensao_diferente_da_base_falha_com_motivo(self):
        base = self._ligada()
        self._lido(base)
        self._rodada()
        self.dimensoes = 5
        doc = self._lido(base, nome="outro.txt", texto="Outro texto sobre ponto eletrônico.")
        self._rodada()
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "falha")
        self.assertIn("dimens", doc.vector_detail.lower())

    def test_falha_do_provedor_volta_para_a_fila_e_desiste_na_terceira(self):
        base = self._ligada()
        doc = self._lido(base)
        with mock.patch(
            "baboon.ai_remote.criar_transporte",
            lambda db, *a, **k: emb._transporte_de_vetores(self.pedidos, status=500, corpo={"error": {"message": "fora"}}),
        ):
            for tentativa in (1, 2, 3):
                self._rodada()
                self.db.refresh(doc)
                if tentativa < 3:
                    self.assertEqual(doc.vector_status, "pendente")
                    self.assertIn(f"{tentativa} de 3", doc.vector_detail)
                    # A próxima tentativa só depois da espera.
                    self.assertEqual(self._rodada(), 0)
                    doc.vector_started_at = _utcnow() - vetores.ESPERA_ENTRE_TENTATIVAS - timedelta(seconds=1)
                    self.db.commit()
        self.assertEqual(doc.vector_status, "falha")
        self.assertTrue(doc.vector_detail)
        self.assertNotIn("chave-falsa-123", doc.vector_detail)

    def test_banco_indisponivel_nao_gasta_tentativa(self):
        base = self._ligada()
        doc = self._lido(base)
        with mock.patch.object(
            vector_stores, "abrir",
            mock.Mock(side_effect=vector_stores.VectorStoreError("indisponivel", "Banco fora do ar.")),
        ):
            self._rodada()
        self.db.refresh(doc)
        self.assertEqual((doc.vector_status, doc.vector_attempts), ("pendente", 0))
        self.assertIn("Banco fora do ar.", doc.vector_detail)
        self.assertEqual(self.pedidos, [])

    def test_troca_de_modelo_no_meio_descarta_o_que_foi_gerado(self):
        base = self._ligada()
        doc = self._lido(base)
        geracao = base.vector_generation
        original = vetores._gerar

        def gerar_e_trocar(*args, **kwargs):
            resultado = original(*args, **kwargs)
            self._salvar(
                self.db.get(BaboonKnowledgeBase, base.id), semantic_enabled=True,
                embedding_provider_id=self.emb.id, embedding_model="emb-falso-2", vector_store_id=self.banco.id,
            )
            return resultado

        with mock.patch.object(vetores, "_gerar", gerar_e_trocar):
            self._rodada()
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "pendente")
        velha = conhecimento.nome_da_colecao(base.id, geracao)
        self.assertNotIn(("gravar", velha), [op[:2] for op in self.falso.ops])

    def test_troca_de_modelo_zera_a_dimensao_da_base(self):
        base = self._ligada()
        self._lido(base)
        self._rodada()
        base = self._salvar(
            self.db.get(BaboonKnowledgeBase, base.id), semantic_enabled=True,
            embedding_provider_id=self.emb.id, embedding_model="emb-falso-2", vector_store_id=self.banco.id,
        )
        self.assertIsNone(base.embedding_dimensions)

    def test_documento_revogado_no_meio_manda_o_que_gravou_para_a_limpeza(self):
        base = self._ligada()
        doc = self._lido(base)
        original = self.falso.gravar

        def gravar_e_revogar(colecao, pontos):
            original(colecao, pontos)
            conhecimento.revogar_documento(self.db, self.admin, doc.id)

        self.falso.gravar = gravar_e_revogar
        self._rodada()
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "desligada")
        self.assertIn(doc.id, [l.document_id for l in self._limpezas()])

    def test_travado_volta_para_a_fila_e_desiste_depois_de_tres(self):
        base = self._ligada()
        doc = self._lido(base)
        doc.vector_status, doc.vector_attempts = "processando", 1
        doc.vector_started_at = _utcnow() - vetores.TRAVADO_APOS - timedelta(minutes=1)
        self.db.commit()
        vetores.reiniciar_vetores_travados(self.db)
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "pendente")
        doc.vector_status, doc.vector_attempts = "processando", 3
        doc.vector_started_at = _utcnow() - vetores.TRAVADO_APOS - timedelta(minutes=1)
        self.db.commit()
        vetores.reiniciar_vetores_travados(self.db)
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "falha")

    def test_gravar_apaga_a_limpeza_pendente_do_mesmo_documento(self):
        base = self._ligada()
        doc = self._lido(base)
        self._rodada()
        conhecimento.revogar_documento(self.db, self.admin, doc.id)
        self.assertEqual(len(self._limpezas()), 1)
        conhecimento.reprocessar_documento(self.db, self.admin, doc.id)
        processamento.processar_proximo(self.db)
        self._rodada()
        self.assertEqual(self._limpezas(), [])
        self.db.refresh(doc)
        self.assertEqual(doc.vector_status, "pronta")


class RevogarTests(_ComVetores):
    def test_revogar_manda_os_vetores_do_documento_para_a_limpeza(self):
        base = self._ligada()
        doc = self._lido(base)
        self._rodada()
        conhecimento.revogar_documento(self.db, self.admin, doc.id)
        self.db.refresh(doc)
        limpezas = self._limpezas()
        self.assertEqual(doc.vector_status, "desligada")
        self.assertEqual(
            [(l.collection, l.document_id) for l in limpezas],
            [(conhecimento.nome_da_colecao(base.id, base.vector_generation), doc.id)],
        )

    def test_revogar_sem_significado_nao_cria_limpeza(self):
        doc = self._lido(self._base(nome="Sem"))
        conhecimento.revogar_documento(self.db, self.admin, doc.id)
        self.assertEqual(self._limpezas(), [])


class LimpezaTests(_ComVetores):
    def _uma_limpeza(self, colecao="savannaz_kb_9_v1", documento=None):
        self.db.add(BaboonVectorCleanup(
            vector_store_id=self.banco.id, collection=colecao, document_id=documento, created_at=_utcnow(),
        ))
        self.db.commit()

    def test_limpeza_de_colecao_apaga_e_some_da_fila(self):
        self._uma_limpeza()
        self.assertEqual(vetores.processar_limpezas(self.db), 1)
        self.assertIn(("apagar_colecao", "savannaz_kb_9_v1"), self.falso.ops)
        self.assertEqual(self._limpezas(), [])

    def test_limpeza_de_documento_apaga_so_o_documento(self):
        self._uma_limpeza(documento=7)
        vetores.processar_limpezas(self.db)
        self.assertIn(("apagar_documento", "savannaz_kb_9_v1", 7), self.falso.ops)
        self.assertNotIn("apagar_colecao", [op[0] for op in self.falso.ops])

    def test_falha_conta_tentativa_e_guarda_o_motivo(self):
        self._uma_limpeza()
        self.falso.falha = vector_stores.VectorStoreError("rede", "O banco não respondeu.")
        vetores.processar_limpezas(self.db)
        (linha,) = self._limpezas()
        self.assertEqual(linha.attempts, 1)
        self.assertEqual(linha.last_error, "O banco não respondeu.")

    def test_banco_indisponivel_nao_conta_tentativa(self):
        self._uma_limpeza()
        with mock.patch.object(
            vector_stores, "abrir",
            mock.Mock(side_effect=vector_stores.VectorStoreError("indisponivel", "Sem configuração.")),
        ):
            vetores.processar_limpezas(self.db)
        (linha,) = self._limpezas()
        self.assertEqual(linha.attempts, 0)

    def test_para_de_tentar_depois_de_vinte(self):
        self._uma_limpeza()
        linha = self._limpezas()[0]
        linha.attempts = vetores.MAX_TENTATIVAS_LIMPEZA
        self.db.commit()
        self.assertEqual(vetores.processar_limpezas(self.db), 0)
        self.assertEqual(self.falso.ops, [])

    def test_worker_limpa_no_maximo_a_cada_dez_minutos(self):
        self._uma_limpeza()
        fabrica = sessionmaker(bind=self.engine)
        with mock.patch.dict(worker._ultima_limpeza_vetores, {"quando": None}):
            worker.rodada_conhecimento(fabrica)
            self._uma_limpeza(colecao="savannaz_kb_9_v2")
            worker.rodada_conhecimento(fabrica)
        self.assertEqual(len(self._limpezas()), 1)
        self.assertEqual(worker.LIMPEZA_VETORES_SEGUNDOS, 600)

    def test_worker_grava_vetores_na_rodada(self):
        base = self._ligada()
        doc = self._lido(base)
        worker.rodada_conhecimento(sessionmaker(bind=self.engine))
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonKnowledgeDocument, doc.id).vector_status, "pronta")


class BuscaHibridaTests(_ComVetores):
    def _pronta(self):
        base = self._ligada(top_k=3)
        a = self._lido(base, "a.txt", "Férias: 30 dias corridos por ano.")
        b = self._lido(base, "b.txt", "O descanso anual deve ser marcado com antecedência.")
        self._rodada()
        self.db.refresh(base)
        return base, a, b

    def _trecho(self, doc):
        return self.db.query(BaboonKnowledgeChunk).filter_by(document_id=doc.id).first().id

    def test_significado_acha_trecho_sem_a_palavra(self):
        base, a, b = self._pronta()
        self.falso.resposta = [self._trecho(b)]
        significado = vetores.ids_por_significado(self.db, [base.id], "prazo de férias")
        achados = busca.buscar(self.db, [base.id], "prazo de férias", significado=significado.ids)
        self.assertEqual({x.documento_id for x in achados}, {a.id, b.id})
        self.assertEqual(self.pedidos[-1]["corpo"]["input"], ["prazo de férias"])

    def test_trecho_nas_duas_listas_vem_primeiro(self):
        base, a, b = self._pronta()
        self.falso.resposta = [self._trecho(b), self._trecho(a)]
        significado = vetores.ids_por_significado(self.db, [base.id], "férias")
        achados = busca.buscar(self.db, [base.id], "férias", significado=significado.ids)
        self.assertEqual(achados[0].documento_id, a.id)

    def test_cada_base_respeita_o_top_k(self):
        base, a, b = self._pronta()
        base = self._salvar(self.db.get(BaboonKnowledgeBase, base.id), top_k=1)
        self.falso.resposta = [self._trecho(b)]
        significado = vetores.ids_por_significado(self.db, [base.id], "férias")
        achados = busca.buscar(self.db, [base.id], "férias", significado=significado.ids)
        self.assertEqual(len(achados), 1)

    def test_documento_revogado_nao_aparece_mesmo_antes_da_limpeza(self):
        base, a, b = self._pronta()
        trecho = self._trecho(b)
        conhecimento.revogar_documento(self.db, self.admin, b.id)
        achados = busca.buscar(self.db, [base.id], "descanso", significado={base.id: [trecho]})
        self.assertEqual(achados, [])

    def test_trecho_de_outra_base_e_ignorado(self):
        base, a, b = self._pronta()
        outra = self._base(nome="Outra")
        achados = busca.buscar(self.db, [outra.id], "xyz", significado={outra.id: [self._trecho(a)]})
        self.assertEqual(achados, [])

    def test_vetor_ainda_nao_pronto_nao_aparece_por_significado(self):
        base, a, b = self._pronta()
        b.vector_status = "pendente"
        self.db.commit()
        achados = busca.buscar(self.db, [base.id], "xyz", significado={base.id: [self._trecho(b)]})
        self.assertEqual(achados, [])

    def test_falha_do_provedor_vira_aviso_e_fica_so_a_palavra(self):
        base, a, b = self._pronta()
        with mock.patch(
            "baboon.ai_remote.criar_transporte",
            lambda db, *a, **k: emb._transporte_de_vetores(self.pedidos, status=500, corpo={"error": {"message": "x"}}),
        ):
            significado = vetores.ids_por_significado(self.db, [base.id], "férias")
        self.assertEqual(significado.ids, {})
        self.assertIn("só por palavra", significado.aviso)

    def test_bases_sem_significado_nao_chamam_o_provedor(self):
        sem = self._base(nome="Sem")
        self._lido(sem)
        antes = len(self.pedidos)
        significado = vetores.ids_por_significado(self.db, [sem.id], "férias")
        self.assertEqual((significado.ids, significado.aviso), ({}, None))
        self.assertEqual(len(self.pedidos), antes)

    def test_duas_bases_do_mesmo_modelo_geram_um_vetor_so(self):
        base, a, b = self._pronta()
        outra = self._ligada(nome="Fiscal")
        self._lido(outra, "c.txt", "Nota fiscal eletrônica.")
        self._rodada()
        antes = len(self.pedidos)
        vetores.ids_por_significado(self.db, [base.id, outra.id], "férias")
        self.assertEqual(len(self.pedidos) - antes, 1)

    def test_bases_de_modelos_diferentes_geram_um_vetor_por_modelo(self):
        base, a, b = self._pronta()
        outra = self._ligada(nome="Fiscal", modelo="emb-falso-2")
        self._lido(outra, "c.txt", "Nota fiscal eletrônica.")
        self._rodada()
        antes = len(self.pedidos)
        vetores.ids_por_significado(self.db, [base.id, outra.id], "férias")
        modelos = sorted(p["corpo"]["model"] for p in self.pedidos[antes:])
        self.assertEqual(modelos, ["emb-falso-1", "emb-falso-2"])


class FerramentaDoAgenteTests(_ComVetores):
    def test_ferramenta_usa_significado_e_avisa_quando_falha(self):
        base = self._ligada()
        self._lido(base, "b.txt", "O descanso anual deve ser marcado com antecedência.")
        self._rodada()
        ferramenta = service._Conhecimento(db=self.db, base_ids=[base.id], nomes=["Normas"])
        self.assertIn("significado", ferramenta.spec().description)
        self.falso.resposta = [self.db.query(BaboonKnowledgeChunk).first().id]
        resultado = ferramenta.buscar("prazo de férias")
        self.assertEqual(len(resultado.excerpts), 1)
        with mock.patch.object(
            vetores, "ids_por_significado",
            return_value=vetores.Significado(ids={}, aviso="Busca por significado indisponível agora; usei só por palavra."),
        ):
            resultado = ferramenta.buscar("descanso")
        self.assertIn("só por palavra", resultado.text)
        self.assertEqual(len(resultado.excerpts), 1)


if __name__ == "__main__":
    unittest.main()
