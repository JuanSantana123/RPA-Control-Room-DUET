"""Configurações › Conhecimento: onde o PDF é lido e qual leitor.

- Duas escolhas independentes: onde (Lion ou máquina de IA) e qual
  leitor (pypdf, pdfminer.six, pypdfium2 ou leitor externo por API).
- Padrão de quem já usava: Lion + pypdf (instalação nova: máquina de IA).
- Cliente antigo que não manda os campos mantém os valores salvos.
- A mudança fica na auditoria.
- A base de conhecimento e os anexos do chat usam o leitor escolhido.

Tudo com banco SQLite em memória e PDFs montados no próprio teste.
"""

from unittest import mock

import test_baboon_chat_attachments as ca
from test_baboon_pdf_readers import _pdf

from baboon import ai_remote, pdf_reading, pdf_remote
from baboon import assistants_service as service
from baboon import knowledge_extract as extracao
from models import BaboonAssistantAuditEvent
from schemas.baboon_assistants import AssistantSettings


class _Base(ca._ComAnexos):
    def _espiar(self, leitor):
        """Troca o leitor por um que anota a chamada e lê de verdade."""

        original = extracao._LEITORES[leitor]
        chamadas = []

        def espiao(conteudo):
            chamadas.append(leitor)
            return original(conteudo)

        troca = mock.patch.dict(extracao._LEITORES, {leitor: espiao})
        troca.start()
        self.addCleanup(troca.stop)
        return chamadas


class ConfiguracaoDoLeitorTests(_Base):
    def test_padrao_e_lion_com_pypdf(self):
        dados = service.obter_configuracoes(self.db)
        self.assertEqual(dados["pdf_reader_location"], "lion")
        self.assertEqual(dados["pdf_reader"], "pypdf")
        self.assertIsNone(dados["pdf_reader_provider_id"])

    def test_tetos_de_cada_opcao_batem_com_o_que_a_leitura_recusa(self):
        dados = service.obter_configuracoes(self.db)
        tetos = {(t["location"], t["reader"]): (t["file_max_mb"], t["site_max_mb"]) for t in dados["reading_ceilings"]}
        self.assertEqual(
            set(tetos),
            # O leitor próprio (ZIP) nunca roda no Lion: essa dupla não existe.
            {(onde, leitor) for onde in service.LUGARES_DO_LEITOR_PDF for leitor in service.LEITORES_PDF}
            - {("lion", "proprio")},
        )
        for (onde, leitor), (arquivo, site) in tetos.items():
            with self.subTest(onde=onde, leitor=leitor):
                if onde == "lion":
                    self.assertEqual((arquivo, site), (None, None))
                    continue
                self.assertEqual(arquivo, pdf_remote.MAX_PDF_BYTES // 2**20)
                self.assertEqual(site, pdf_remote.MAX_TEXTO_BYTES // 2**20)
                # O PDF do tamanho do teto, em base64, ainda cabe no pedido ao leitor externo.
                self.assertLess(arquivo * 2**20 * 4 / 3, ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES)
        tela = AssistantSettings(**dados).model_dump()
        self.assertEqual(tela["reading_ceilings"], dados["reading_ceilings"])

    def test_externo_pela_maquina_recusa_acima_do_teto_antes_de_enviar(self):
        config = {"pdf_reader_location": "cheetah", "pdf_reader": "externo", "pdf_reader_provider_id": None}
        with mock.patch.object(pdf_remote, "MAX_PDF_BYTES", 2 * 2**20), \
                mock.patch.object(pdf_reading, "configuracao", lambda _db: config), \
                self.assertRaisesRegex(pdf_reading.LeitorIndisponivel, "máximo 2 MB"):
            pdf_reading.extrair(self.db, "pdf", b"%PDF-" + b"x" * (2 * 2**20))

    def test_salva_qualquer_combinacao_e_audita(self):
        for onde in ("lion", "cheetah"):
            for leitor in ("pypdf", "pdfminer", "pypdfium2"):
                with self.subTest(onde=onde, leitor=leitor):
                    dados = self._configurar(pdf_reader_location=onde, pdf_reader=leitor)
                    self.assertEqual((dados["pdf_reader_location"], dados["pdf_reader"]), (onde, leitor))
        detalhes = [e.detail or "" for e in self.db.query(BaboonAssistantAuditEvent).all()]
        self.assertTrue(any("pdf_reader_location: lion -> cheetah" in d for d in detalhes), detalhes)
        self.assertTrue(any("pdf_reader: pypdf -> pdfminer" in d for d in detalhes), detalhes)

    def test_cliente_antigo_sem_os_campos_mantem(self):
        self._configurar(pdf_reader_location="cheetah", pdf_reader="pypdfium2")
        antigo = {c: v for c, v in service.obter_configuracoes(self.db).items() if c in service.CAMPOS_DA_CONFIGURACAO}
        service.salvar_configuracoes(self.db, self.admin, **antigo)
        dados = service.obter_configuracoes(self.db)
        self.assertEqual((dados["pdf_reader_location"], dados["pdf_reader"]), ("cheetah", "pypdfium2"))

    def test_valores_invalidos(self):
        for campos in (
            {"pdf_reader_location": "nuvem"}, {"pdf_reader_location": 1},
            {"pdf_reader": "pymupdf"}, {"pdf_reader": 2},
            {"pdf_reader": "externo"},
            {"pdf_reader": "externo", "pdf_reader_provider_id": 999999},
            {"pdf_reader": "pypdf", "pdf_reader_provider_id": True},
        ):
            with self.subTest(campos=campos):
                self.assertEqual(self._status(lambda: self._configurar(**campos)), 422)

    def test_leitor_externo_nao_aceita_provedor_de_conversa(self):
        self.assertEqual(
            self._status(lambda: self._configurar(pdf_reader="externo", pdf_reader_provider_id=self.provedor.id)),
            422,
        )

    def test_leitor_local_esquece_o_provedor(self):
        dados = self._configurar(pdf_reader="pdfminer", pdf_reader_provider_id=None)
        self.assertIsNone(dados["pdf_reader_provider_id"])


class LeituraUsaAConfiguracaoTests(_Base):
    def test_base_de_conhecimento_le_com_o_leitor_escolhido(self):
        chamadas = self._espiar("pdfminer")
        self._configurar(pdf_reader="pdfminer")
        normas = self._base()
        documento = ca.conhecimento.adicionar_arquivo(
            self.db, self.admin, normas.id, "ferias.pdf", _pdf(["Ferias: 30 dias."]),
        )
        while ca.kb.processamento.processar_proximo(self.db):
            pass
        self.db.expire_all()
        lido = self.db.get(ca.BaboonKnowledgeDocument, documento.id)
        self.assertEqual(lido.status, "pronta", lido.error_message if hasattr(lido, "error_message") else "")
        self.assertEqual(chamadas, ["pdfminer"])

    def test_anexo_do_chat_le_com_o_leitor_escolhido(self):
        chamadas = self._espiar("pypdfium2")
        self._configurar(pdf_reader="pypdfium2")
        anexo = self._anexar(nome="nota.pdf", texto=_pdf(["Saldo: 12 dias."]))
        self.assertEqual(anexo.status, "pronto")
        self.assertIn("12 dias", anexo.extracted_text)
        self.assertEqual(chamadas, ["pypdfium2"])

    def test_outro_tipo_nao_passa_pelo_leitor_de_pdf(self):
        chamadas = self._espiar("pdfminer")
        self._configurar(pdf_reader="pdfminer")
        self._anexar(nome="nota.txt", texto="Saldo: 12 dias.")
        self.assertEqual(chamadas, [])
