"""Agentes, etapa E2: bases de conhecimento.

- Base de conhecimento = documentos (arquivo subido ou site) que o Lion
  lê, quebra em trechos e busca por palavra.
- Três níveis por papel: ler (ver e buscar), contribuir (pôr e tirar
  documentos), promover (mudar a base, seus papéis e excluir).
  Quem gerencia os Agentes e quem criou a base têm "promover".
- O caminho do arquivo no servidor nunca sai do Lion.
- Tipo do arquivo vem do conteúdo, não da extensão.

Tudo com banco SQLite em memória, pasta temporária e valores falsos.
"""

import io
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import test_baboon_assistants as base

from sqlalchemy.orm import sessionmaker

from baboon import ai_provider
from baboon import assistants_service as service
from baboon import knowledge_extract as extracao
from baboon import knowledge_search as busca
from baboon import knowledge_processing as processamento
from baboon import knowledge_worker as worker
from baboon import knowledge_service as conhecimento
from baboon.assistants_service import AssistantServiceError
from models import (
    BaboonAssistantKnowledge,
    BaboonAssistantDefaults,
    BaboonKnowledgeBase,
    BaboonKnowledgeChunk,
    BaboonKnowledgeDocument,
)


def docx_falso(paragrafos: list[str]) -> bytes:
    corpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragrafos)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{corpo}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arquivo:
        arquivo.writestr("[Content_Types].xml", "<Types/>")
        arquivo.writestr("word/document.xml", xml)
    return buffer.getvalue()


def _anexos_na_pasta_do_teste(teste):
    """A rodada do worker limpa os anexos do chat: nunca na pasta real."""

    from baboon import chat_attachments

    anexos = mock.patch.object(chat_attachments, "anexos_root", lambda: teste.pasta / "anexos")
    anexos.start()
    teste.addCleanup(anexos.stop)


class _Base(unittest.TestCase):
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status

    def setUp(self):
        base.AssistantsServiceTests.setUp(self)
        self.pasta = Path(tempfile.mkdtemp(prefix="savannaz-conhecimento-"))
        raiz = mock.patch.object(conhecimento, "knowledge_root", lambda: self.pasta)
        raiz.start()
        self.addCleanup(raiz.stop)
        _anexos_na_pasta_do_teste(self)
        self.addCleanup(shutil.rmtree, self.pasta, True)

    tearDown = base.AssistantsServiceTests.tearDown

    def _base(self, usuario=None, nome="Normas RH", papeis=None, **campos):
        dados = {"description": "Normas internas", "chunk_size": 1200, "chunk_overlap": 150, "top_k": 5}
        dados.update(campos)
        return conhecimento.salvar_base(
            self.db, usuario or self.admin, base_id=None, name=nome,
            roles=papeis if papeis is not None else [(self.rh.id, "ler")], **dados,
        )


class BaseTests(_Base):
    def test_quem_gerencia_e_quem_cria_agentes_criam_base(self):
        self.assertEqual(self._base().name, "Normas RH")
        self.assertEqual(self._base(self.carla, nome="Do criador").created_by_user_id, self.carla.id)

    def test_quem_so_conversa_nao_cria_base(self):
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(self.ana)
        self.assertEqual(erro.exception.status_code, 403)

    def test_nome_repetido_e_recusado(self):
        self._base()
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(nome="normas rh")
        self.assertEqual(erro.exception.status_code, 409)

    def test_faixas_dos_trechos(self):
        for campos in ({"chunk_size": 50}, {"chunk_overlap": 700}, {"top_k": 0}, {"top_k": 51}):
            with self.subTest(campos=campos), self.assertRaises(AssistantServiceError) as erro:
                self._base(nome=f"x{len(campos)}{list(campos.values())[0]}", **campos)
            self.assertEqual(erro.exception.status_code, 422)

    def test_nivel_invalido_e_recusado(self):
        with self.assertRaises(AssistantServiceError) as erro:
            self._base(papeis=[(self.rh.id, "dono")])
        self.assertEqual(erro.exception.status_code, 422)

    def test_niveis(self):
        normas = self._base(papeis=[(self.rh.id, "ler"), (self.vendas.id, "contribuir")])
        self.assertEqual(conhecimento.nivel_na_base(self.db, self.admin, normas), "promover")
        self.assertEqual(conhecimento.nivel_na_base(self.db, self.ana, normas), "ler")
        self.assertEqual(conhecimento.nivel_na_base(self.db, self.bruno, normas), "contribuir")
        self.assertIsNone(conhecimento.nivel_na_base(self.db, self.carla, normas))
        da_carla = self._base(self.carla, nome="Da Carla", papeis=[])
        self.assertEqual(conhecimento.nivel_na_base(self.db, self.carla, da_carla), "promover")

    def test_lista_so_mostra_bases_que_a_pessoa_le(self):
        self._base()
        self._base(nome="Vendas", papeis=[(self.vendas.id, "ler")])
        self.assertEqual([b["name"] for b in conhecimento.listar_bases(self.db, self.ana)], ["Normas RH"])
        self.assertEqual(len(conhecimento.listar_bases(self.db, self.admin)), 2)

    def test_editar_base_exige_promover(self):
        normas = self._base(papeis=[(self.rh.id, "contribuir")])
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.salvar_base(
                self.db, self.ana, base_id=normas.id, name="Outro", description=None,
                chunk_size=1200, chunk_overlap=150, top_k=5, roles=[],
            )
        self.assertEqual(erro.exception.status_code, 403)

    def test_quem_nao_le_recebe_404(self):
        normas = self._base(papeis=[])
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.obter_base(self.db, self.ana, normas.id)
        self.assertEqual(erro.exception.status_code, 404)

    def test_excluir_base_usada_por_agente_e_recusado(self):
        normas = self._base()
        self.db.add(BaboonAssistantKnowledge(assistant_id=self.assistente.id, base_id=normas.id))
        self.db.commit()
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.excluir_base(self.db, self.admin, normas.id)
        self.assertEqual(erro.exception.status_code, 409)
        self.assertIn(self.assistente.name, erro.exception.message)

    def test_excluir_base_apaga_documentos_e_arquivos(self):
        normas = self._base(papeis=[])
        doc = conhecimento.adicionar_arquivo(self.db, self.admin, normas.id, "a.txt", b"texto qualquer")
        guardado = self.pasta / "files" / doc.storage_key
        self.assertTrue(guardado.is_file())
        conhecimento.excluir_base(self.db, self.admin, normas.id)
        self.assertIsNone(self.db.get(BaboonKnowledgeBase, normas.id))
        self.assertEqual(self.db.query(BaboonKnowledgeDocument).count(), 0)
        self.assertFalse(guardado.exists())


class DocumentoTests(_Base):
    def setUp(self):
        super().setUp()
        self.normas = self._base(papeis=[(self.rh.id, "ler"), (self.vendas.id, "contribuir")])

    def test_contribuir_sobe_arquivo_pendente(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "ferias.txt", "Férias: 30 dias".encode())
        self.assertEqual((doc.status, doc.kind, doc.content_type), ("pendente", "arquivo", "txt"))
        self.assertEqual(len(doc.sha256), 64)
        item = conhecimento.serializar_documento(doc)
        self.assertNotIn("storage_key", item)
        self.assertNotIn(str(self.pasta), str(item))

    def test_ler_nao_sobe_arquivo(self):
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.adicionar_arquivo(self.db, self.ana, self.normas.id, "a.txt", b"x")
        self.assertEqual(erro.exception.status_code, 403)

    def test_tipo_vem_do_conteudo(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "normas.bin", docx_falso(["Oi"]))
        self.assertEqual(doc.content_type, "docx")
        pdf = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "x.txt", b"%PDF-1.7\n...")
        self.assertEqual(pdf.content_type, "pdf")

    def test_executavel_e_recusado_mesmo_com_extensao_txt(self):
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"MZ\x90\x00\x03\x00\x00\x00")
        self.assertEqual(erro.exception.status_code, 422)

    def test_zip_que_nao_e_office_e_recusado(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as arquivo:
            arquivo.writestr("virus.exe", "x")
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.docx", buffer.getvalue())
        self.assertEqual(erro.exception.status_code, 422)

    def test_arquivo_repetido_na_base_e_recusado(self):
        conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"mesmo texto")
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "b.txt", b"mesmo texto")
        self.assertEqual(erro.exception.status_code, 409)

    def test_arquivo_vazio_e_maior_que_o_limite(self):
        with self.assertRaises(AssistantServiceError):
            conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"")
        with mock.patch.object(conhecimento, "_limite_arquivo_bytes", lambda db: 10):
            with self.assertRaises(AssistantServiceError) as erro:
                conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"x" * 11)
        self.assertEqual(erro.exception.status_code, 413)

    def test_site_aceita_http_e_https(self):
        doc = conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, "https://intranet.exemplo/normas")
        self.assertEqual((doc.kind, doc.status, doc.url), ("site", "pendente", "https://intranet.exemplo/normas"))
        for errado in ("ftp://x/y", "file:///c:/segredo.txt", "javascript:alert(1)", "intranet/normas"):
            with self.subTest(errado=errado), self.assertRaises(AssistantServiceError) as erro:
                conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, errado)
            self.assertEqual(erro.exception.status_code, 422)

    def test_site_repetido_e_recusado(self):
        conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, "https://intranet.exemplo/a")
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, "https://intranet.exemplo/a")
        self.assertEqual(erro.exception.status_code, 409)

    def test_revogar_tira_trechos_e_reprocessar_volta_a_pendente(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        self.db.add(BaboonKnowledgeChunk(
            document_id=doc.id, base_id=self.normas.id, position=0, location="linhas 1-1",
            text="texto", search_text="texto",
        ))
        doc.status = "pronta"
        self.db.commit()
        conhecimento.revogar_documento(self.db, self.bruno, doc.id)
        self.assertEqual(self.db.get(BaboonKnowledgeDocument, doc.id).status, "revogada")
        self.assertEqual(self.db.query(BaboonKnowledgeChunk).count(), 0)
        conhecimento.reprocessar_documento(self.db, self.bruno, doc.id)
        self.assertEqual(self.db.get(BaboonKnowledgeDocument, doc.id).status, "pendente")

    def test_revogado_nao_conta_como_repetido_mas_nao_volta_em_dobro(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        conhecimento.revogar_documento(self.db, self.bruno, doc.id)
        novo = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        self.assertNotEqual(novo.id, doc.id)
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.reprocessar_documento(self.db, self.bruno, doc.id)
        self.assertEqual(erro.exception.status_code, 409)

    def test_ler_nao_revoga(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        with self.assertRaises(AssistantServiceError) as erro:
            conhecimento.revogar_documento(self.db, self.ana, doc.id)
        self.assertEqual(erro.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()


def xlsx_falso(abas: dict[str, list[list[str]]]) -> bytes:
    """XLSX mínimo: texto em sharedStrings, número direto na célula."""

    compartilhados: list[str] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arquivo:
        folhas, rels = [], []
        for indice, (nome, linhas) in enumerate(abas.items(), start=1):
            xml_linhas = []
            for numero, valores in enumerate(linhas, start=1):
                celulas = []
                for coluna, valor in enumerate(valores):
                    ref = f"{chr(65 + coluna)}{numero}"
                    if valor.isdigit():
                        celulas.append(f'<c r="{ref}"><v>{valor}</v></c>')
                    else:
                        compartilhados.append(valor)
                        celulas.append(f'<c r="{ref}" t="s"><v>{len(compartilhados) - 1}</v></c>')
                xml_linhas.append(f'<row r="{numero}">{"".join(celulas)}</row>')
            arquivo.writestr(
                f"xl/worksheets/sheet{indice}.xml",
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(xml_linhas)}</sheetData></worksheet>',
            )
            folhas.append(f'<sheet name="{nome}" sheetId="{indice}" r:id="rId{indice}"/>')
            rels.append(f'<Relationship Id="rId{indice}" Target="worksheets/sheet{indice}.xml"/>')
        arquivo.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(folhas)}</sheets></workbook>',
        )
        arquivo.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(rels)}</Relationships>',
        )
        arquivo.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            + "".join(f"<si><t>{t}</t></si>" for t in compartilhados) + "</sst>",
        )
    return buffer.getvalue()


class ExtracaoTests(unittest.TestCase):
    def test_busca_sem_acento_e_minusculas(self):
        self.assertEqual(extracao.normalizar_busca("  Férias  ANUAIS\nçÃo "), "ferias anuais cao")

    def test_txt_guarda_numero_da_linha(self):
        doc = extracao.extrair("txt", "primeira\n\nterceira".encode("utf-8"))
        self.assertEqual([(u.tipo, u.numero, u.texto) for u in doc.unidades],
                         [("linha", 1, "primeira"), ("linha", 3, "terceira")])

    def test_html_ignora_script_e_pega_titulo(self):
        html = (
            "<html><head><title> Normas </title><style>x{}</style></head><body>"
            "<script>alert(1)</script><h1>Férias</h1><p>30 dias &amp; aviso</p></body></html>"
        )
        doc = extracao.extrair("html", html.encode("utf-8"))
        self.assertEqual(doc.titulo, "Normas")
        self.assertEqual([u.texto for u in doc.unidades], ["Férias", "30 dias & aviso"])

    def test_docx_por_paragrafo(self):
        doc = extracao.extrair("docx", docx_falso(["Um", "", "Dois"]))
        self.assertEqual([(u.tipo, u.numero, u.texto) for u in doc.unidades],
                         [("parágrafo", 1, "Um"), ("parágrafo", 2, "Dois")])

    def test_xlsx_por_aba_e_linha(self):
        doc = extracao.extrair("xlsx", xlsx_falso({"Férias": [["Nome", "Dias"], ["Ana", "30"]], "Outra": [["x"]]}))
        self.assertEqual([(u.grupo, u.numero, u.texto) for u in doc.unidades], [
            ("aba Férias", 1, "Nome | Dias"), ("aba Férias", 2, "Ana | 30"), ("aba Outra", 1, "x"),
        ])

    def test_xml_com_entidades_e_recusado(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as arquivo:
            arquivo.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>')
        with self.assertRaises(extracao.ExtracaoFalhou):
            extracao.extrair("docx", buffer.getvalue())

    def test_zip_que_expande_demais_e_recusado(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as arquivo:
            arquivo.writestr("word/document.xml", b"<x>" + b"a" * 5_000_000 + b"</x>")
        with self.assertRaises(extracao.ExtracaoFalhou) as erro:
            extracao.extrair("docx", buffer.getvalue())
        self.assertIn("suspeito", str(erro.exception))

    def test_docx_corrompido_vira_falha_controlada(self):
        with self.assertRaises(extracao.ExtracaoFalhou):
            extracao.extrair("docx", b"PK\x03\x04lixo")

    def test_pdf_sem_biblioteca_vira_falha_controlada(self):
        with mock.patch.dict("sys.modules", {"pypdf": None}):
            with self.assertRaises(extracao.ExtracaoFalhou) as erro:
                extracao.extrair("pdf", b"%PDF-1.4 falso")
        self.assertIn("PDF", str(erro.exception))

    def test_quebra_junta_ate_o_tamanho_com_sobreposicao(self):
        unidades = [extracao.Unidade("linha", n, f"palavra{n} " * 10) for n in range(1, 7)]
        trechos = extracao.quebrar(unidades, tamanho=250, sobreposicao=40)
        self.assertGreater(len(trechos), 1)
        self.assertTrue(all(len(t.text) <= 250 + 40 for t in trechos))
        self.assertEqual(trechos[0].location, "linhas 1-2")
        # O segundo trecho começa com o fim do primeiro.
        self.assertIn("palavra2", trechos[1].text)

    def test_quebra_nao_mistura_abas(self):
        unidades = [
            extracao.Unidade("linha", 1, "a", "aba X"),
            extracao.Unidade("linha", 1, "b", "aba Y"),
        ]
        self.assertEqual([t.location for t in extracao.quebrar(unidades, 1000, 100)],
                         ["aba X, linha 1", "aba Y, linha 1"])

    def test_unidade_maior_que_o_tamanho_e_cortada(self):
        trechos = extracao.quebrar([extracao.Unidade("página", 3, "x" * 1000)], tamanho=400, sobreposicao=50)
        self.assertEqual(len(trechos), 3)
        self.assertTrue(all(t.location == "página 3" for t in trechos))


class _RespostaFalsa:
    def __init__(self, corpo: bytes, url: str, tamanho: str | None = None):
        self._corpo, self._url = corpo, url
        self.headers = {"Content-Length": tamanho} if tamanho else {}

    def read(self, limite=-1):
        return self._corpo if limite < 0 else self._corpo[:limite]

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _AbridorFalso:
    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro, self.pedidos = resposta, erro, []

    def open(self, pedido, timeout=None):
        self.pedidos.append((pedido.full_url, timeout))
        if self.erro:
            raise self.erro
        return self.resposta


class ProcessamentoTests(_Base):
    def setUp(self):
        super().setUp()
        self.normas = self._base(papeis=[(self.vendas.id, "contribuir")], chunk_size=200, chunk_overlap=20)
        acordar = mock.patch("baboon.knowledge_worker.acordar_worker_conhecimento")
        acordar.start()
        self.addCleanup(acordar.stop)

    def _doc(self, documento_id):
        self.db.expire_all()
        return self.db.get(BaboonKnowledgeDocument, documento_id)

    def test_arquivo_vira_trechos_com_lugar_e_texto_sem_acento(self):
        texto = "\n".join(f"Linha {n}: férias e descanso anual" for n in range(1, 20))
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "normas.txt", texto.encode())
        self.assertTrue(processamento.processar_proximo(self.db))
        doc = self._doc(doc.id)
        self.assertEqual((doc.status, doc.content_type, doc.attempts), ("pronta", "txt", 1))
        trechos = self.db.query(BaboonKnowledgeChunk).order_by(BaboonKnowledgeChunk.position).all()
        self.assertEqual(doc.chunk_count, len(trechos))
        self.assertGreater(len(trechos), 1)
        self.assertTrue(trechos[0].location.startswith("linhas 1-"))
        self.assertIn("ferias", trechos[0].search_text)
        self.assertIn("férias", trechos[0].text)
        self.assertFalse(processamento.processar_proximo(self.db))

    def test_mudar_o_trecho_le_de_novo_os_documentos_da_base(self):
        texto = "\n".join(f"Linha {n}: férias e descanso anual" for n in range(1, 40))
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "normas.txt", texto.encode())
        revogado = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "velho.txt", b"Texto antigo")
        processamento.processar_proximo(self.db)
        processamento.processar_proximo(self.db)
        conhecimento.revogar_documento(self.db, self.bruno, revogado.id)
        antes = self._doc(doc.id).chunk_count

        # Só top_k: os trechos continuam valendo.
        conhecimento.salvar_base(
            self.db, self.admin, base_id=self.normas.id, name="Normas RH", description=None,
            chunk_size=200, chunk_overlap=20, top_k=9, roles=[(self.vendas.id, "contribuir")],
        )
        self.assertEqual(self._doc(doc.id).status, "pronta")

        conhecimento.salvar_base(
            self.db, self.admin, base_id=self.normas.id, name="Normas RH", description=None,
            chunk_size=600, chunk_overlap=20, top_k=9, roles=[(self.vendas.id, "contribuir")],
        )
        self.assertEqual(self._doc(doc.id).status, "pendente")
        self.assertEqual(self._doc(revogado.id).status, "revogada")
        # Os trechos antigos seguem na busca até a nova leitura terminar.
        self.assertEqual(self.db.query(BaboonKnowledgeChunk).filter_by(document_id=doc.id).count(), antes)
        self.assertTrue(processamento.processar_proximo(self.db))
        self.assertLess(self._doc(doc.id).chunk_count, antes)

    def test_documento_sem_texto_vira_falha_com_motivo(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "vazio.txt", b"   \n  \n")
        processamento.processar_proximo(self.db)
        doc = self._doc(doc.id)
        self.assertEqual(doc.status, "falha")
        self.assertIn("Nenhum texto", doc.status_detail)

    def test_arquivo_sumido_vira_falha_sem_caminho(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        (self.pasta / "files" / doc.storage_key).unlink()
        processamento.processar_proximo(self.db)
        doc = self._doc(doc.id)
        self.assertEqual(doc.status, "falha")
        self.assertNotIn(str(self.pasta), doc.status_detail)

    def test_erro_inesperado_nao_vaza_excecao(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        with mock.patch.object(extracao, "extrair", side_effect=RuntimeError("C:\\segredo\\caminho")):
            with self.assertLogs("control_room", level="ERROR"):
                processamento.processar_proximo(self.db)
        doc = self._doc(doc.id)
        self.assertEqual(doc.status, "falha")
        self.assertNotIn("segredo", doc.status_detail)

    def test_revogado_durante_o_processamento_nao_ganha_trechos(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        pego = processamento.pegar_proximo(self.db)
        conhecimento.revogar_documento(self.db, self.bruno, doc.id)
        processamento.processar_documento(self.db, pego)
        self.assertEqual(self._doc(doc.id).status, "revogada")
        self.assertEqual(self.db.query(BaboonKnowledgeChunk).count(), 0)

    def test_travado_volta_para_a_fila_e_falha_depois_de_tres(self):
        doc = conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto")
        pego = processamento.pegar_proximo(self.db)
        pego.processing_started_at = pego.processing_started_at - processamento.TRAVADO_APOS * 2
        self.db.commit()
        self.assertEqual(processamento.reiniciar_travados(self.db), 1)
        self.assertEqual(self._doc(doc.id).status, "pendente")
        pego = processamento.pegar_proximo(self.db)
        pego.attempts = processamento.MAX_TENTATIVAS
        pego.processing_started_at = pego.processing_started_at - processamento.TRAVADO_APOS * 2
        self.db.commit()
        processamento.reiniciar_travados(self.db)
        self.assertEqual(self._doc(doc.id).status, "falha")

    def test_site_usa_titulo_da_pagina_e_limites_da_configuracao(self):
        doc = conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, "https://intranet.exemplo/normas")
        html = b"<html><head><title>Normas da empresa</title></head><body><p>Ferias: 30 dias.</p></body></html>"
        abridor = _AbridorFalso(_RespostaFalsa(html, "https://intranet.exemplo/normas"))
        processamento.processar_proximo(self.db, abridor)
        doc = self._doc(doc.id)
        self.assertEqual((doc.status, doc.title, doc.content_type), ("pronta", "Normas da empresa", "html"))
        self.assertEqual(abridor.pedidos, [("https://intranet.exemplo/normas", 30)])

    def test_site_com_erro_http_vira_falha_curta(self):
        import urllib.error

        doc = conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, "https://intranet.exemplo/x")
        erro = urllib.error.HTTPError("https://intranet.exemplo/x", 404, "Not Found", {}, io.BytesIO(b"corpo secreto"))
        processamento.processar_proximo(self.db, _AbridorFalso(erro=erro))
        doc = self._doc(doc.id)
        self.assertEqual((doc.status, doc.status_detail), ("falha", "O site respondeu com erro 404."))

    def test_site_maior_que_o_limite_e_recusado(self):
        resposta = _RespostaFalsa(b"x" * 2048, "https://a.exemplo/")
        with self.assertRaises(processamento.SiteFalhou):
            processamento.baixar_site("https://a.exemplo/", max_bytes=1024, timeout=5, max_redirects=1,
                                      abridor=_AbridorFalso(resposta))
        resposta = _RespostaFalsa(b"x", "https://a.exemplo/", tamanho="999999")
        with self.assertRaises(processamento.SiteFalhou):
            processamento.baixar_site("https://a.exemplo/", max_bytes=1024, timeout=5, max_redirects=1,
                                      abridor=_AbridorFalso(resposta))

    def test_redirecionamento_confere_esquema_e_quantidade(self):
        import urllib.request

        manipulador = processamento._Redirecionamentos(1)
        pedido = urllib.request.Request("https://a.exemplo/")
        with self.assertRaises(processamento.SiteFalhou):
            manipulador.redirect_request(pedido, None, 302, "Found", {}, "file:///C:/Windows/win.ini")
        manipulador = processamento._Redirecionamentos(1)
        manipulador.redirect_request(pedido, None, 302, "Found", {}, "https://a.exemplo/b")
        with self.assertRaises(processamento.SiteFalhou):
            manipulador.redirect_request(pedido, None, 302, "Found", {}, "https://a.exemplo/c")

    def test_rodada_do_worker_processa_e_nunca_lanca(self):
        conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "a.txt", b"texto um")
        conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, "b.txt", b"texto dois")
        fabrica = sessionmaker(bind=self.engine)
        self.assertEqual(worker.rodada_conhecimento(fabrica), 2)
        with mock.patch.object(processamento, "reiniciar_travados", side_effect=RuntimeError("x")):
            with self.assertLogs("control_room", level="ERROR"):
                self.assertEqual(worker.rodada_conhecimento(fabrica), 0)


# ============================================================
# P3: busca, ferramenta do agente e citações
# ============================================================


class _ComDocumentos(_Base):
    def setUp(self):
        super().setUp()
        acordar = mock.patch("baboon.knowledge_worker.acordar_worker_conhecimento")
        acordar.start()
        self.addCleanup(acordar.stop)

    def _pronto(self, base, nome, texto, usuario=None):
        documento = conhecimento.adicionar_arquivo(self.db, usuario or self.admin, base.id, nome, texto.encode())
        while processamento.processar_proximo(self.db):
            pass
        self.db.expire_all()
        return self.db.get(BaboonKnowledgeDocument, documento.id)


class BuscaTests(_ComDocumentos):
    def test_termos_sem_acento_sem_pontuacao_e_sem_repeticao(self):
        self.assertEqual(busca.termos_da_busca("Prazo de FÉRIAS, férias? RH!"), ["prazo", "de", "ferias", "rh"])
        self.assertEqual(busca.termos_da_busca("  ?? - "), [])
        self.assertLessEqual(len(busca.termos_da_busca(" ".join(f"t{n}" for n in range(200)))), busca.MAX_TERMOS)

    def test_acha_sem_acento_e_poe_o_mais_relevante_primeiro(self):
        normas = self._base()
        self._pronto(normas, "ferias.txt", "Férias: o prazo para marcar férias é de 30 dias.")
        self._pronto(normas, "vr.txt", "Vale refeição: crédito mensal. Prazo do crédito: dia 5.")
        achados = busca.buscar(self.db, [normas.id], "qual o prazo das ferias")
        self.assertEqual([a.titulo for a in achados], ["ferias.txt", "vr.txt"])
        self.assertIn("30 dias", achados[0].texto)
        self.assertEqual(achados[0].local, "linha 1")

    def test_ignora_revogado_base_fora_da_lista_e_busca_vazia(self):
        normas, outra = self._base(), self._base(nome="Outra")
        revogado = self._pronto(normas, "velho.txt", "Férias antigas: 20 dias.")
        self._pronto(outra, "outra.txt", "Férias de outra base.")
        conhecimento.revogar_documento(self.db, self.admin, revogado.id)
        self.assertEqual(busca.buscar(self.db, [normas.id], "ferias"), [])
        self.assertEqual(busca.buscar(self.db, [], "ferias"), [])
        self.assertEqual(busca.buscar(self.db, [outra.id], "?!"), [])

    def test_cada_base_devolve_no_maximo_o_top_k_dela(self):
        normas = self._base(top_k=2, chunk_size=200, chunk_overlap=0)
        self._pronto(normas, "muitas.txt", "\n".join(f"Férias regra {n}: " + "texto " * 30 for n in range(10)))
        self.assertEqual(len(busca.buscar(self.db, [normas.id], "ferias")), 2)


class AgenteComConhecimentoTests(_ComDocumentos):
    def setUp(self):
        super().setUp()
        self.normas = self._base(papeis=[(self.rh.id, "ler")])
        self.ferias = self._pronto(self.normas, "ferias.txt", "Férias: 30 dias corridos por ano.")
        self.perguntas_da_busca = []

        def responder_com_busca(**kwargs):
            self.respostas.append(kwargs)
            nomes = [t.name for t in kwargs["tools"]]
            trechos = []
            if "buscar_conhecimento" in nomes:
                self.perguntas_da_busca.append("ferias")
                trechos = kwargs["executar"]("buscar_conhecimento", "ferias").excerpts
            return ai_provider.Answer(
                text="São 30 dias.", excerpts=trechos, cited_indexes={0} if trechos else set(),
                model=kwargs["model"], tool_calls=1 if trechos else 0,
            )

        troca = mock.patch.object(service.ai_provider, "responder", responder_com_busca)
        troca.start()
        self.addCleanup(troca.stop)

    def _ligar(self, base_ids, usuario=None, publicar=True, assistente=None):
        assistente = assistente or self.assistente
        service.salvar_assistente(
            self.db, usuario or self.admin, assistant_id=assistente.id, name=assistente.name,
            description=assistente.description, instructions=assistente.instructions,
            provider_id=assistente.provider_id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            knowledge_base_ids=base_ids,
        )
        if publicar:
            service.publicar_assistente(self.db, usuario or self.admin, assistente.id, True)

    def _ferramentas_da_ultima(self):
        return [t.name for t in self.respostas[-1]["tools"]]

    def test_versao_ja_publicada_sem_bases_nao_aparece_como_alterada(self):
        dados = service.serializar_assistente_admin(self.db, self.assistente)
        self.assertFalse(dados["draft_changed"])
        self.assertEqual(dados["knowledge_base_ids"], [])

    def test_base_ligada_vira_ferramenta_e_a_resposta_cita_o_documento(self):
        self._ligar([self.normas.id])
        resposta = self._perguntar_ana()
        self.assertIn("buscar_conhecimento", self._ferramentas_da_ultima())
        self.assertEqual([f["name"] for f in resposta["message"]["files"]], ["ferias.txt"])
        referencia = self.db.query(base.BaboonMessageReference).filter_by(knowledge_document_id=self.ferias.id).one()
        self.assertIsNone(referencia.source_id)
        self.assertTrue(referencia.cited)
        auditoria = self.db.query(base.BaboonAssistantAuditEvent).filter_by(event="chat.ask").all()[-1]
        self.assertIn("buscar_conhecimento", auditoria.detail)

    def test_trecho_vai_para_a_ia_com_documento_e_lugar(self):
        self._ligar([self.normas.id])
        kit_saida = []

        def responder(**kwargs):
            kit_saida.append(kwargs["executar"]("buscar_conhecimento", "ferias"))
            return ai_provider.Answer(text="ok", model=kwargs["model"])

        with mock.patch.object(service.ai_provider, "responder", responder):
            self._perguntar_ana()
        trecho = kit_saida[0].excerpts[0]
        self.assertEqual(trecho.arquivo, "ferias.txt (linha 1)")
        self.assertIn("30 dias", trecho.texto)

    def test_sem_nada_encontrado_a_ia_recebe_aviso_e_nao_erro(self):
        self._ligar([self.normas.id])
        saidas = []

        def responder(**kwargs):
            saidas.append(kwargs["executar"]("buscar_conhecimento", "aposentadoria"))
            return ai_provider.Answer(text="ok", model=kwargs["model"])

        with mock.patch.object(service.ai_provider, "responder", responder):
            self._perguntar_ana()
        self.assertIsNone(saidas[0].error)
        self.assertEqual(saidas[0].excerpts, [])
        self.assertIn("Nada encontrado", saidas[0].text)

    def test_quem_nao_le_a_base_nao_recebe_a_ferramenta(self):
        so_vendas = self._base(nome="Só vendas", papeis=[(self.vendas.id, "ler")])
        self._pronto(so_vendas, "metas.txt", "Metas de férias da equipe de vendas.")
        self._ligar([so_vendas.id])
        self._perguntar_ana()
        self.assertNotIn("buscar_conhecimento", self._ferramentas_da_ultima())

    def test_busca_usa_so_as_bases_da_versao_publicada(self):
        self._ligar([self.normas.id], publicar=False)
        self._perguntar_ana()
        self.assertNotIn("buscar_conhecimento", self._ferramentas_da_ultima())
        self.assertTrue(service.serializar_assistente_admin(self.db, self.assistente)["draft_changed"])

    def test_ligar_base_que_nao_le_e_recusado_sem_dizer_o_nome(self):
        escondida = self._base(nome="Diretoria secreta", papeis=[])
        meu = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Meu agente", description=None, instructions="",
            provider_id=None, role_ids=[], source_ids=[],
        )
        with self.assertRaises(service.AssistantServiceError) as erro:
            self._ligar([escondida.id], usuario=self.carla, publicar=False, assistente=meu)
        self.assertEqual(erro.exception.status_code, 422)
        self.assertNotIn("Diretoria", erro.exception.message)

    def test_campo_ausente_mantem_as_bases_ligadas(self):
        self._ligar([self.normas.id])
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="Outra.", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
        )
        dados = service.serializar_assistente_admin(self.db, self.assistente)
        self.assertEqual(dados["knowledge_base_ids"], [self.normas.id])

    def test_baixar_documento_citado_e_bloquear_depois_de_revogar(self):
        self._ligar([self.normas.id])
        resposta = self._perguntar_ana()
        referencia_id = resposta["message"]["files"][0]["id"]
        nome, conteudo = service.baixar_referencia(self.db, self.ana, referencia_id)
        self.assertEqual((nome, conteudo), ("ferias.txt", "Férias: 30 dias corridos por ano.".encode()))
        conhecimento.revogar_documento(self.db, self.admin, self.ferias.id)
        self.assertEqual(self._status(lambda: service.baixar_referencia(self.db, self.ana, referencia_id)), 404)

    def test_quem_perde_a_leitura_da_base_nao_baixa(self):
        self._ligar([self.normas.id])
        referencia_id = self._perguntar_ana()["message"]["files"][0]["id"]
        conhecimento.salvar_base(
            self.db, self.admin, base_id=self.normas.id, name="Normas RH", description=None,
            chunk_size=1200, chunk_overlap=150, top_k=5, roles=[],
        )
        self.assertEqual(self._status(lambda: service.baixar_referencia(self.db, self.ana, referencia_id)), 404)

    def test_site_citado_mostra_o_endereco_e_nao_baixa(self):
        site = conhecimento.adicionar_site(self.db, self.admin, self.normas.id, "https://intranet.exemplo/ferias")
        html = b"<html><head><title>Ferias na intranet</title></head><body>Ferias: regra do site.</body></html>"
        resposta_falsa = _RespostaFalsa(html, "https://intranet.exemplo/ferias")
        processamento.processar_proximo(self.db, _AbridorFalso(resposta_falsa))
        conhecimento.revogar_documento(self.db, self.admin, self.ferias.id)
        self._ligar([self.normas.id])
        arquivos = self._perguntar_ana()["message"]["files"]
        self.assertEqual(arquivos[0]["name"], "Ferias na intranet")
        self.assertEqual(arquivos[0]["url"], "https://intranet.exemplo/ferias")
        self.assertEqual(self._status(lambda: service.baixar_referencia(self.db, self.ana, arquivos[0]["id"])), 409)
        self.assertTrue(site.id)

    def test_fonte_que_responde_sozinha_avisa_que_as_bases_ficam_de_fora(self):
        self._ligar([self.normas.id])
        capacidades = {"tools": [], "responder": True, "baixar": False}
        with mock.patch.object(service, "_capacidades", lambda versao: capacidades), \
                mock.patch.object(service.sources, "responder", lambda *a, **k: service.sources.ResponderOutput(texto="Oi.", arquivos=[])):
            resposta = self._perguntar_ana()
        self.assertTrue(any("bases de conhecimento" in a for a in resposta["message"]["notices"]))

    def _perguntar_ana(self):
        return service.enviar_pergunta(
            self.db, self.ana, assistant_id=self.assistente.id, conversation_id=None, question="Férias?",
        )


class SessaoComConhecimentoTests(_ComDocumentos):
    """Modo sessão: não há índice de citação; documento consultado conta como citado."""

    def setUp(self):
        super().setUp()
        from baboon import provider_session, provider_template

        self.provider_session = provider_session
        self.normas = self._base(papeis=[(self.ti.id, "ler")])
        self._pronto(self.normas, "ferias.txt", "Férias: 30 dias corridos por ano.")
        self.sessao = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Sessao", model="modelo-sessao", api_key="chave-falsa",
            base_url="https://provedor.exemplo/v1", template=provider_template.molde_pronto("openai_agents"),
        )
        self.agente = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Agente sessão", description=None,
            instructions="Responda.", provider_id=self.sessao.id, role_ids=[self.ti.id], source_ids=[],
            ai_device_ids=[base.MAQUINA], knowledge_base_ids=[self.normas.id],
        )
        service.publicar_assistente(self.db, self.admin, self.agente.id, True)
        self.ferramentas = []

        def perguntar(**kwargs):
            self.ferramentas.append([t.name for t in kwargs["tools"]])
            if "buscar_conhecimento" in self.ferramentas[-1]:
                kwargs["executar"]("buscar_conhecimento", "ferias")
            return provider_session.Rodada(
                text="São 30 dias.", model="modelo-sessao", imagens=[], aprovacao=None,
                estado={"guardados": {"sessao": "s1"}},
            )

        for nome, funcao in (("perguntar", perguntar), ("encerrar", lambda **_: None)):
            troca = mock.patch.object(service.provider_session, nome, funcao)
            troca.start()
            self.addCleanup(troca.stop)

    def test_documento_consultado_na_sessao_aparece_como_citado(self):
        resposta = service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.agente.id, conversation_id=None, question="Férias?",
        )
        self.assertIn("buscar_conhecimento", self.ferramentas[0])
        self.assertEqual([a["name"] for a in resposta["message"]["files"]], ["ferias.txt"])
        referencia = self.db.query(base.BaboonMessageReference).one()
        self.assertTrue(referencia.cited)
        self.assertIsNone(referencia.source_id)


RODAR_NO_POSTGRES = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"


@unittest.skipUnless(
    RODAR_NO_POSTGRES,
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class BuscaNoPostgresTests(unittest.TestCase):
    """A busca de produção (to_tsquery/ts_rank_cd/search_vector) num PostgreSQL descartável."""

    def setUp(self):
        from database import criar_banco, engine
        from sqlalchemy import text

        if "savannaz_test" not in os.environ.get("DATABASE_URL", ""):
            self.fail("Este teste exige um banco descartável do usuário savannaz_test.")
        self.engine, self.text = engine, text
        self._zerar()
        self.addCleanup(self._zerar)
        criar_banco()
        self.pasta = Path(tempfile.mkdtemp(prefix="savannaz-conhecimento-pg-"))
        self.addCleanup(shutil.rmtree, self.pasta, True)
        raiz = mock.patch.object(conhecimento, "knowledge_root", lambda: self.pasta)
        raiz.start()
        self.addCleanup(raiz.stop)
        _anexos_na_pasta_do_teste(self)
        self.db = sessionmaker(bind=engine)()
        self.addCleanup(self.db.close)
        # Este teste é da busca: a leitura fica neste servidor.
        self.db.add(BaboonAssistantDefaults(id=1, pdf_reader_location="lion"))
        self.db.commit()

    def _zerar(self):
        with self.engine.begin() as conexao:
            conexao.execute(self.text("DROP SCHEMA public CASCADE"))
            conexao.execute(self.text("CREATE SCHEMA public"))

    def _base(self, nome, top_k=5, chunk_size=1200):
        linha = BaboonKnowledgeBase(name=nome, chunk_size=chunk_size, chunk_overlap=0, top_k=top_k)
        self.db.add(linha)
        self.db.commit()
        return linha

    def _documento(self, base_linha, nome, texto):
        conteudo = texto.encode()
        documento = BaboonKnowledgeDocument(
            base_id=base_linha.id, kind="arquivo", title=nome, content_type="txt", size_bytes=len(conteudo),
            sha256="0" * 64, storage_key=conhecimento._guardar(conteudo), status="pendente",
        )
        self.db.add(documento)
        self.db.commit()
        while processamento.processar_proximo(self.db):
            pass
        return documento

    def test_vetor_gravado_acento_ordem_top_k_e_palavra_vazia(self):
        normas = self._base("Normas")
        self._documento(normas, "ferias.txt", "Férias: o prazo para marcar férias é de 30 dias.")
        self._documento(normas, "vr.txt", "Vale refeição: crédito mensal. Prazo do crédito: dia 5.")
        vazios = self.db.execute(
            self.text("SELECT count(*) FROM baboon_knowledge_chunks WHERE search_vector IS NULL")
        ).scalar_one()
        self.assertEqual(vazios, 0)

        achados = busca.buscar(self.db, [normas.id], "qual o prazo das FERIAS")
        self.assertEqual([a.titulo for a in achados], ["ferias.txt", "vr.txt"])
        self.assertEqual(achados[0].local, "linha 1")
        self.assertEqual(busca.buscar(self.db, [normas.id], "de"), [])
        self.assertEqual(busca.buscar(self.db, [normas.id], "?!"), [])

        pequena = self._base("Pequena", top_k=2, chunk_size=200)
        self._documento(pequena, "muitas.txt", "\n".join(f"Férias regra {n}: " + "texto " * 30 for n in range(10)))
        self.assertEqual(len(busca.buscar(self.db, [pequena.id], "ferias")), 2)
        self.assertEqual(len(busca.buscar(self.db, [pequena.id, normas.id], "ferias")), 3)
