"""Leitor externo de PDF: provedor de IA com a finalidade "documentos".

- O molde é livre (JSON): nenhum serviço fica fixo no código.
- O provedor lê PDF e devolve texto; nunca responde num agente nem age.
- O pedido sai do Lion ou de uma máquina de IA, conforme a configuração.
- Nenhuma mensagem de erro mostra a chave.

Tudo com SQLite em memória, transporte falso e valores falsos.
"""

import base64
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx2
import test_baboon_chat_attachments as ca
from test_baboon_pdf_readers import _pdf

from baboon import ai_provider, ai_remote, document_provider, pdf_reading
from baboon import assistants_service as service
from baboon import document_template as molde_doc
from baboon import knowledge_extract as extracao
from baboon.assistants_service import AssistantServiceError
from baboon.provider_template import MoldeInvalido

CHAVE = "chave-falsa-123"
ENDERECO = "https://doc.exemplo.test/v1"


def molde_documentos(**mudancas) -> dict:
    molde = {
        "pedido": {
            "metodo": "POST",
            "caminho": "/ocr",
            "cabecalhos": {"Authorization": "Bearer {chave}"},
            "corpo": {
                "model": "{{modelo}}",
                "document": {"type": "document_url", "document_url": "{{documento_data_url}}"},
            },
        },
        "resposta": {"texto": "pages[*].markdown", "erro_mensagem": "error.message"},
    }
    molde.update(mudancas)
    return molde


def transporte_falso(pedidos: list, *, status=200, corpo=None):
    if corpo is None:
        corpo = {"pages": [{"markdown": "Saldo: 12 dias."}, {"markdown": "Fim."}]}

    def responder(request):
        pedidos.append({
            "url": str(request.url), "headers": dict(request.headers), "corpo": json.loads(request.content or b"{}"),
        })
        return httpx2.Response(status, json=corpo)

    return httpx2.MockTransport(responder)


class MoldeDeDocumentosTests(unittest.TestCase):
    def _recusa(self, molde, texto):
        with self.assertRaisesRegex(MoldeInvalido, texto):
            molde_doc.validar_molde(molde)

    def test_molde_valido_passa(self):
        molde = molde_documentos(modelos={"caminho": "/models", "lista": "data", "id": "id"})
        self.assertIs(molde_doc.validar_molde(molde), molde)

    def test_corpo_sem_documento_e_recusado(self):
        molde = molde_documentos()
        molde["pedido"]["corpo"] = {"model": "{{modelo}}"}
        self._recusa(molde, "documento")

    def test_variavel_desconhecida_e_recusada(self):
        molde = molde_documentos()
        molde["pedido"]["corpo"]["x"] = "{{textos}}"
        self._recusa(molde, "textos")

    def test_chave_no_corpo_e_recusada(self):
        molde = molde_documentos()
        molde["pedido"]["corpo"]["x"] = "{chave}"
        self._recusa(molde, "chave")

    def test_chave_no_caminho_antes_da_interrogacao_e_recusada(self):
        molde = molde_documentos()
        molde["pedido"]["caminho"] = "/{chave}/ocr"
        with self.assertRaises(MoldeInvalido):
            molde_doc.validar_molde(molde)

    def test_resposta_sem_texto_e_recusada(self):
        self._recusa(molde_documentos(resposta={"erro_mensagem": "error.message"}), "resposta.texto")

    def test_campo_desconhecido_e_recusado(self):
        self._recusa(molde_documentos(inventado=1), "inventado")


class LerPdfTests(unittest.TestCase):
    def _ler(self, molde=None, conteudo=b"%PDF-falso", **kw):
        pedidos = kw.pop("pedidos", [])
        kw.setdefault("transport", transporte_falso(pedidos, **{c: kw.pop(c) for c in ("status", "corpo") if c in kw}))
        return document_provider.ler_pdf(molde or molde_documentos(), CHAVE, "ocr-1", ENDERECO, conteudo, **kw)

    def _erro(self, **kw):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._ler(**kw)
        return erro.exception

    def test_manda_o_pdf_e_devolve_uma_pagina_por_item(self):
        pedidos: list = []
        lido = self._ler(pedidos=pedidos)
        self.assertEqual([(u.tipo, u.numero, u.texto) for u in lido.unidades],
                         [("página", 1, "Saldo: 12 dias."), ("página", 2, "Fim.")])
        self.assertEqual(pedidos[0]["url"], f"{ENDERECO}/ocr")
        self.assertEqual(pedidos[0]["headers"]["authorization"], f"Bearer {CHAVE}")
        self.assertEqual(pedidos[0]["corpo"]["model"], "ocr-1")
        self.assertEqual(pedidos[0]["corpo"]["document"]["document_url"],
                         "data:application/pdf;base64," + base64.b64encode(b"%PDF-falso").decode())

    def test_base64_puro_e_tipo_mime(self):
        molde = molde_documentos()
        molde["pedido"]["corpo"] = {"file": "{{documento}}", "mime": "{{tipo_mime}}"}
        pedidos: list = []
        self._ler(molde, pedidos=pedidos)
        self.assertEqual(pedidos[0]["corpo"],
                         {"file": base64.b64encode(b"%PDF-falso").decode(), "mime": "application/pdf"})

    def test_texto_unico_vira_uma_pagina(self):
        molde = molde_documentos(resposta={"texto": "text"})
        lido = self._ler(molde, corpo={"text": "Tudo junto."})
        self.assertEqual([(u.numero, u.texto) for u in lido.unidades], [(1, "Tudo junto.")])

    def test_pagina_em_branco_nao_muda_o_numero_das_outras(self):
        lido = self._ler(corpo={"pages": [{"markdown": ""}, {"markdown": "Dois."}]})
        self.assertEqual([(u.numero, u.texto) for u in lido.unidades], [(2, "Dois.")])

    def test_documento_sem_texto_nao_e_erro_de_molde(self):
        self.assertEqual(self._ler(corpo={"pages": [{"markdown": ""}]}).unidades, [])

    def test_texto_fora_do_lugar_aponta_o_molde(self):
        for corpo in ({"outra": 1}, {"pages": []}, {"pages": [{"markdown": 5}]}):
            with self.subTest(corpo=corpo):
                erro = self._erro(corpo=corpo)
                self.assertEqual((erro.code, erro.detalhe), ("documento_sem_texto", "resposta.texto"))

    def test_chave_recusada(self):
        self.assertEqual(self._erro(status=401, corpo={"error": {"message": "x"}}).code, "chave_invalida")

    def test_pdf_acima_do_limite_nem_sai(self):
        pedidos: list = []
        erro = self._erro(pedidos=pedidos, conteudo=b"x" * 3000, limite_bytes=2000)
        self.assertEqual(erro.code, "documento_grande_ia")
        self.assertEqual(pedidos, [])

    def test_teste_de_conexao_manda_um_pdf_de_verdade(self):
        pedidos: list = []
        paginas = document_provider.testar_conexao(
            molde_documentos(), CHAVE, "ocr-1", ENDERECO, transport=transporte_falso(pedidos))
        self.assertEqual(paginas, 2)
        enviado = base64.b64decode(pedidos[0]["corpo"]["document"]["document_url"].split(",", 1)[1])
        lido = extracao.extrair("pdf", enviado)
        self.assertIn("SAVANNAZ", lido.unidades[0].texto)

    def test_teste_de_conexao_sem_texto_falha(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            document_provider.testar_conexao(
                molde_documentos(), CHAVE, "ocr-1", ENDERECO,
                transport=transporte_falso([], corpo={"pages": [{"markdown": ""}]}))
        self.assertEqual(erro.exception.code, "documento_sem_texto")


class _ComLeitorExterno(ca._ComAnexos):
    def setUp(self):
        super().setUp()
        self.leitor = self._salvar_leitor()

    def _salvar_leitor(self, **mudancas):
        campos = dict(provider_id=None, name="Leitor OCR", model="ocr-1", api_key=CHAVE, base_url=ENDERECO,
                      template=molde_documentos(), purpose="documentos")
        campos.update(mudancas)
        return service.salvar_provedor(self.db, self.admin, **campos)

    def _ligar(self, onde="lion"):
        return self._configurar(pdf_reader_location=onde, pdf_reader="externo", pdf_reader_provider_id=self.leitor.id)

    def _falha(self, funcao):
        with self.assertRaises(AssistantServiceError) as erro:
            funcao()
        return erro.exception


class ProvedorDeDocumentosTests(_ComLeitorExterno):
    def test_salva_e_nunca_age(self):
        leitor = self._salvar_leitor(name="Outro", acts=True)
        self.assertEqual(leitor.purpose, "documentos")
        self.assertFalse(leitor.acts)

    def test_molde_de_conversa_e_recusado(self):
        erro = self._falha(lambda: self._salvar_leitor(name="Outro", template=self.provedor.template))
        self.assertEqual(erro.status_code, 422)
        self.assertIn("Molde inválido", erro.message)

    def test_agente_nao_aceita_o_leitor_e_diz_o_motivo(self):
        self.assertNotIn("Leitor OCR", [p.name for p in service.listar_provedores(self.db, purpose="conversa")])
        erro = self._falha(lambda: service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Outro", description=None, instructions="x",
            provider_id=self.leitor.id, role_ids=[self.rh.id], source_ids=[]))
        self.assertEqual(erro.status_code, 422)
        self.assertIn("documentos", erro.message)

    def test_nao_exclui_o_leitor_em_uso(self):
        self._ligar()
        erro = self._falha(lambda: service.excluir_provedor(self.db, self.admin, self.leitor.id))
        self.assertEqual(erro.status_code, 409)
        self.assertIn("leitor de PDF", erro.message)

    def test_nao_muda_o_uso_do_leitor_em_uso(self):
        self._ligar()
        erro = self._falha(lambda: self._salvar_leitor(
            provider_id=self.leitor.id, purpose="conversa", template=self.provedor.template, api_key=None))
        self.assertEqual(erro.status_code, 409)
        self.assertIn("leitor de PDF", erro.message)

    def test_fora_de_uso_pode_excluir(self):
        self._ligar()
        self._configurar(pdf_reader="pypdf", pdf_reader_provider_id=None)
        service.excluir_provedor(self.db, self.admin, self.leitor.id)
        self.assertNotIn("Leitor OCR", [p.name for p in service.listar_provedores(self.db)])

    def test_testar_conexao_sai_do_lugar_configurado(self):
        for onde, do_lion in (("lion", True), ("cheetah", False)):
            with self.subTest(onde=onde):
                self._ligar(onde)
                with mock.patch.object(ai_remote, "criar_transporte",
                                       return_value=transporte_falso([])) as remoto, \
                     mock.patch.object(pdf_reading, "_transporte_do_lion", return_value=transporte_falso([])) as local:
                    resultado = service.testar_provedor(self.db, self.admin, self.leitor.id)
                self.assertEqual(resultado, {"pages": 2})
                self.assertEqual((local.called, remoto.called), (do_lion, not do_lion))


class LeituraExternaTests(_ComLeitorExterno):
    def _com(self, transporte):
        troca = mock.patch.object(pdf_reading, "_transporte_do_lion", return_value=transporte)
        troca.start()
        self.addCleanup(troca.stop)

    def test_lion_le_pelo_provedor(self):
        pedidos: list = []
        self._com(transporte_falso(pedidos))
        self._ligar()
        anexo = self._anexar(nome="nota.pdf", texto=_pdf(["Escaneado"]))
        self.assertEqual(anexo.status, "pronto")
        self.assertIn("Saldo: 12 dias.", anexo.extracted_text)
        self.assertEqual(pedidos[0]["headers"]["authorization"], f"Bearer {CHAVE}")

    def test_cheetah_le_pela_maquina_de_ia(self):
        self._ligar("cheetah")
        with mock.patch.object(ai_remote, "criar_transporte", return_value=transporte_falso([])) as remoto:
            lido = pdf_reading.extrair(self.db, "pdf", _pdf(["x"]))
        self.assertTrue(remoto.called)
        self.assertEqual(len(lido.unidades), 2)

    def test_cheetah_aceita_pdf_escaneado_de_varios_mega(self):
        self._ligar("cheetah")
        with mock.patch.object(ai_remote, "criar_transporte", return_value=transporte_falso([])) as remoto:
            lido = pdf_reading.extrair(self.db, "pdf", b"%PDF-" + b"x" * 5_000_000)
        self.assertEqual(len(lido.unidades), 2)
        self.assertEqual(remoto.call_args.kwargs["limite_pedido"], ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES)

    def test_transporte_da_maquina_respeita_o_limite_recebido(self):
        class Parado(Exception):
            pass

        executor = mock.Mock(db=None)
        executor.todos_cheios.side_effect = Parado
        pedido = httpx2.Request("POST", ENDERECO, json={"d": "x" * 3_000_000})
        for limite, esperado in ((ai_remote.MAX_PEDIDO_BYTES, ai_provider.ProviderError),
                                 (ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES, Parado)):
            with self.subTest(limite=limite), tempfile.TemporaryDirectory() as pasta, \
                 mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(pasta) / f"{sha}.zip"):
                transporte = ai_remote.TransporteNaMaquina(
                    executor, prazo_final=time.monotonic() + 60, limite_resposta=1000, limite_pedido=limite)
                with self.assertRaises(esperado):
                    transporte.handle_request(pedido)

    def test_cheetah_recusa_pdf_grande_antes_de_enviar(self):
        troca = mock.patch.object(ai_remote, "MAX_PEDIDO_DOCUMENTO_BYTES", 1_900_000)
        troca.start()
        self.addCleanup(troca.stop)
        self._ligar("cheetah")
        pedidos: list = []
        with mock.patch.object(ai_remote, "criar_transporte", return_value=transporte_falso(pedidos)):
            with self.assertRaisesRegex(extracao.ExtracaoFalhou, "grande demais"):
                pdf_reading.extrair(self.db, "pdf", b"%PDF-" + b"x" * 1_500_000)
        self.assertEqual(pedidos, [])

    def test_lion_aceita_o_mesmo_pdf_grande(self):
        self._com(transporte_falso([]))
        self._ligar()
        self.assertEqual(len(pdf_reading.extrair(self.db, "pdf", b"%PDF-" + b"x" * 1_500_000).unidades), 2)

    def test_falha_aparece_no_documento_sem_a_chave_nem_o_detalhe(self):
        self._com(transporte_falso([], status=400, corpo={"error": {"message": f"segredo {CHAVE} interno"}}))
        self._ligar()
        normas = self._base()
        documento = ca.conhecimento.adicionar_arquivo(self.db, self.admin, normas.id, "a.pdf", _pdf(["x"]))
        while ca.kb.processamento.processar_proximo(self.db):
            pass
        self.db.expire_all()
        lido = self.db.get(ca.BaboonKnowledgeDocument, documento.id)
        self.assertEqual(lido.status, "falha")
        self.assertIn("Leitor de PDF", lido.status_detail)
        self.assertNotIn(CHAVE, lido.status_detail)
        self.assertNotIn("interno", lido.status_detail)

    def test_anexo_com_leitor_fora_do_ar_avisa_em_vez_de_dizer_sem_texto(self):
        self._com(transporte_falso([], status=401, corpo={}))
        self._ligar()
        erro = self._falha(lambda: self._anexar(nome="nota.pdf", texto=_pdf(["x"])))
        self.assertEqual(erro.status_code, 502)
        self.assertIn("Leitor de PDF", erro.message)
        self.assertEqual(list(self.pasta_anexos.iterdir()), [])


class RotasDoProvedorDeDocumentosTests(unittest.TestCase):
    def test_contrato_aceita_documentos(self):
        from typing import get_args

        from models.assistants import AI_PROVIDER_PURPOSES
        from schemas.baboon_assistants import ProviderPurpose

        self.assertEqual(set(get_args(ProviderPurpose)), set(AI_PROVIDER_PURPOSES))
        self.assertIn("documentos", AI_PROVIDER_PURPOSES)


if __name__ == "__main__":
    unittest.main()
