"""Leitura de qualquer arquivo e de sites na máquina de IA (Cheetah).

O pacote interno "documentos" roda aqui como roda lá: extraído numa
pasta vazia e executado por outro Python com -I, sem nada do Lion no
caminho. O site é um servidor deste teste em 127.0.0.1.
"""

import ast
import base64
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import test_baboon_chat_attachments as ca
import test_baboon_knowledge as kb
from test_baboon_pdf_readers import _pdf

from baboon import (
    ai_provider,
    ai_remote,
    document_remote,
    document_wait,
    knowledge_extract as extracao,
    knowledge_processing as processamento,
    knowledge_service as conhecimento,
    pdf_reading,
    pdf_remote,
    site_download,
    source_remote,
    sources,
)
from baboon import assistants_service as service
from baboon.sources import SourceError
from models import BaboonAssistantDefaults, BaboonKnowledgeDocument

RAIZ = Path(__file__).resolve().parents[1]
BAIXAR_DE_VERDADE = sources.baixar

RODAR = """
import json, sys
sys.path.insert(0, sys.argv[1])
import fonte
pedido = json.loads(sys.stdin.buffer.read())
nome, conteudo = fonte.baixar(pedido["referencia"], {"config": pedido["config"], "credencial": pedido["credencial"]})
sys.stdout.buffer.write(json.dumps({"ok": True, "nome": nome, "tamanho": len(conteudo)}).encode() + b"\\n" + conteudo)
"""


def xlsx_falso(linhas: list[list[str]]) -> bytes:
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    corpo = "".join(
        f'<row r="{n}">' + "".join(
            f'<c r="{chr(65 + i)}{n}" t="inlineStr"><is><t>{v}</t></is></c>' for i, v in enumerate(linha)) + "</row>"
        for n, linha in enumerate(linhas, start=1))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as arquivo:
        arquivo.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>'
                         '<sheet name="Férias" sheetId="1" r:id="rId1"/></sheets></workbook>')
        arquivo.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/'
                         'package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        arquivo.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><sheetData>{corpo}</sheetData></worksheet>')
    return saida.getvalue()


class _Maquina:
    """Executor falso: extrai o pacote e roda em outro Python, como o Cheetah."""

    db = None

    def __init__(self, falhas=(), resposta=None, cheios=0):
        self.falhas, self.resposta, self.cheios = list(falhas), resposta, cheios
        self.pedidos: list[dict] = []
        self.hashes: list[str] = []
        self.tempos: list[float] = []

    def todos_cheios(self):
        self.cheios -= 1
        return self.cheios >= 0

    def __call__(self, sha256, pedido, timeout, limite_saida):
        self.pedidos.append(pedido)
        self.hashes.append(sha256)
        self.tempos.append(timeout)
        if self.falhas:
            raise SourceError(self.falhas.pop(0))
        if self.resposta is not None:
            return json.dumps({"ok": True, "nome": "x", "tamanho": len(self.resposta)}).encode() + b"\n" + self.resposta
        with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryDirectory() as vazia:
            with zipfile.ZipFile(ai_remote.caminho_pacote(sha256)) as arquivo:
                arquivo.extractall(pasta)
            feito = subprocess.run(
                [sys.executable, "-I", "-c", RODAR, pasta], input=json.dumps(pedido).encode(),
                capture_output=True, cwd=vazia, timeout=60)
        if feito.returncode:
            raise AssertionError(feito.stderr.decode("utf-8", "replace"))
        return feito.stdout


def _pasta_de_pacotes(teste):
    tmp = tempfile.TemporaryDirectory()
    teste.addCleanup(tmp.cleanup)
    troca = mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(tmp.name) / f"{sha}.zip")
    troca.start()
    teste.addCleanup(troca.stop)


class _Site(BaseHTTPRequestHandler):
    def do_GET(self):
        paginas = {
            "/": (200, "text/html", "<html><head><title>Normas</title></head><body><p>Férias: 30 dias.</p></body></html>".encode()),
            "/pdf": (200, "application/pdf", _pdf(["Saldo"])),
            "/grande": (200, "text/plain", b"x" * (2 * 1024 * 1024)),
            "/vazia": (200, "text/plain", b""),
            "/binario": (200, "application/octet-stream", b"\x00\x01\x02" * 50),
        }
        if self.path.startswith("/volta"):
            self.send_response(302)
            self.send_header("Location", "/volta2")
            self.end_headers()
            return
        status, tipo, corpo = paginas.get(self.path, (404, "text/plain", b"corpo secreto"))
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        pass


def _servidor(teste) -> str:
    servidor = HTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    teste.addCleanup(servidor.server_close)
    teste.addCleanup(servidor.shutdown)
    return f"http://127.0.0.1:{servidor.server_port}"


class PacoteTests(unittest.TestCase):
    def test_pacote_e_estavel_e_so_tem_codigo(self):
        document_remote.pacote.cache_clear()
        primeiro = document_remote.pacote()
        document_remote.pacote.cache_clear()
        self.assertEqual(primeiro, document_remote.pacote())
        with zipfile.ZipFile(io.BytesIO(primeiro[1])) as arquivo:
            nomes = sorted(arquivo.namelist())
            fontes = {nome: arquivo.read(nome) for nome in nomes}
        self.assertEqual(nomes, ["fonte.py", "knowledge_extract.py", "site_download.py"])
        for nome, texto in fontes.items():
            # Fim de linha do Windows mudaria o SHA-256 de uma instalação para outra.
            self.assertNotIn(b"\r", texto, nome)
            ast.parse(texto, feature_version=(3, 9))

    def test_so_usa_a_biblioteca_padrao(self):
        _, conteudo = document_remote.pacote()
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            for nome in arquivo.namelist():
                for no in ast.parse(arquivo.read(nome)).body:
                    modulos = []
                    if isinstance(no, ast.Import):
                        modulos = [a.name for a in no.names]
                    elif isinstance(no, ast.ImportFrom):
                        modulos = [no.module]
                    for modulo in modulos:
                        raiz = modulo.split(".")[0]
                        self.assertTrue(raiz in sys.stdlib_module_names or raiz in ("knowledge_extract", "site_download"),
                                        f"{nome}: {modulo}")

    def test_os_pacotes_que_ja_estao_nas_maquinas_nao_mudam(self):
        # Mudar um destes faria toda máquina publicada se preparar de novo.
        self.assertEqual(ai_remote.pacote_da_ia()[0][:16], "a1952bc2f9fe5766")
        self.assertEqual(document_wait.pacote()[0][:16], "a3f0a08ffdf307dd")
        self.assertEqual({leitor: pdf_remote.pacote(leitor)[0][:16] for leitor in extracao.LEITORES_PDF}, {
            "pypdf": "85e5b14515e77731", "pdfminer": "53168811fefdced2", "pypdfium2": "2bc87880f15411b2"})

    def test_mensagens_aceitas_sao_as_que_a_leitura_usa(self):
        arvore = ast.parse((RAIZ / "baboon/knowledge_extract.py").read_text(encoding="utf-8"))
        textos = {
            no.exc.args[0].value for no in ast.walk(arvore)
            if isinstance(no, ast.Raise) and isinstance(no.exc, ast.Call)
            and getattr(no.exc.func, "id", "") == "ExtracaoFalhou" and isinstance(no.exc.args[0], ast.Constant)
        }
        self.assertEqual(textos - {"Leitor de PDF desconhecido."}, set(document_remote.MENSAGENS_DE_LEITURA))


class LeituraTests(unittest.TestCase):
    def setUp(self):
        _pasta_de_pacotes(self)

    def _ler(self, maquina, tipo, conteudo, **extra):
        return document_remote.ler_arquivo(maquina, tipo, conteudo, dormir=lambda s: None, **extra)

    def test_le_cada_tipo_igual_ao_lion(self):
        documentos = {
            "docx": kb.docx_falso(["Férias: 30 dias", "Segundo"]),
            "xlsx": xlsx_falso([["Nome", "Saldo"], ["Ana", "12"]]),
            "txt": "linha um\n\nação".encode("cp1252"),
            "csv": b"a;b\n1;2",
            "md": b"# Titulo\ntexto",
            "html": b"<html><head><title>T</title></head><body><p>Oi</p></body></html>",
        }
        for tipo, conteudo in documentos.items():
            with self.subTest(tipo=tipo):
                local = extracao.extrair(tipo, conteudo)
                self.assertTrue(local.unidades)
                self.assertEqual(self._ler(_Maquina(), tipo, conteudo), local)

    def test_documento_ruim_tem_a_mensagem_do_lion(self):
        ruim = io.BytesIO()
        with zipfile.ZipFile(ruim, "w") as arquivo:
            arquivo.writestr("word/document.xml", "<a>")
        with self.assertRaises(extracao.ExtracaoFalhou) as erro:
            self._ler(_Maquina(), "docx", ruim.getvalue())
        self.assertEqual(str(erro.exception), "Documento corrompido.")
        self.assertNotIsInstance(erro.exception, pdf_remote.LeitorIndisponivel)

    def test_arquivo_nao_vai_dentro_do_pacote(self):
        maquina = _Maquina()
        self._ler(maquina, "txt", b"segredo")
        self.assertEqual(maquina.hashes, [document_remote.pacote()[0]])
        self.assertEqual(base64.b64decode(maquina.pedidos[0]["credencial"]["documento"]), b"segredo")

    def test_resposta_estranha_e_recusada(self):
        certo = {"tipo": "txt", "tamanho": 1, "titulo": None, "unidades": [["linha", 1, "x", ""]]}
        ruins = [b"", b"[]\n", b"\xff\n", b'{"falha": "<b>x</b>"}\n', b'{"falha": "leitura", "mensagem": "<b>x</b>"}\n']
        for troca in ({"unidades": "x"}, {"unidades": [["linha", 1, "x"]]}, {"unidades": [["outra", 1, "x", ""]]},
                      {"unidades": [["linha", True, "x", ""]]}, {"unidades": [["linha", 1, 2, ""]]},
                      {"unidades": [["linha", 1, "\ud800", ""]]}, {"titulo": 3}, {"tipo": "exe"}, {"tamanho": "1"}):
            ruins.append(json.dumps({**certo, **troca}).encode() + b"\n")
        self._ler(_Maquina(resposta=json.dumps(certo).encode() + b"\n"), "txt", b"x")
        for resposta in ruins:
            with self.subTest(resposta=resposta[:80]):
                with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
                    self._ler(_Maquina(resposta=resposta), "txt", b"x")
                self.assertNotIn("<b>", str(erro.exception))

    def test_nulo_no_texto_sai(self):
        resposta = json.dumps({"tipo": "txt", "tamanho": 1, "titulo": "a\x00b",
                               "unidades": [["linha", 1, "a\x00b", ""]]}).encode() + b"\n"
        lido = self._ler(_Maquina(resposta=resposta), "txt", b"x")
        self.assertEqual((lido.titulo, lido.unidades[0].texto), ("ab", "ab"))

    def test_acima_do_limite_nao_e_enviado(self):
        maquina = _Maquina()
        with mock.patch.object(pdf_remote, "MAX_PDF_BYTES", 10):
            with self.assertRaisesRegex(pdf_remote.LeitorIndisponivel, "grande"):
                self._ler(maquina, "txt", b"x" * 11)
        self.assertEqual(maquina.pedidos, [])

    def test_falta_de_maquina_e_diferente_de_falha(self):
        for codigo, classe in (("sem_maquina_ia", pdf_remote.SemMaquinaDeIA),
                               ("instalacao_em_andamento", pdf_remote.SemMaquinaDeIA),
                               ("device_indisponivel", pdf_remote.MaquinaNaoRespondeu)):
            with self.subTest(codigo=codigo):
                with self.assertRaises(classe):
                    self._ler(_Maquina(falhas=[codigo]), "txt", b"x")
        agora = iter(range(0, 100_000, 100))
        with self.assertRaises(pdf_remote.SemMaquinaDeIA):
            self._ler(_Maquina(cheios=10_000), "txt", b"x", relogio=lambda: next(agora))
        with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
            self._ler(_Maquina(falhas=["execucao"]), "txt", b"x")
        self.assertNotIsInstance(erro.exception, (pdf_remote.SemMaquinaDeIA, pdf_remote.MaquinaNaoRespondeu))
        self.assertIn("arquivo", str(erro.exception))


class SiteTests(unittest.TestCase):
    def setUp(self):
        _pasta_de_pacotes(self)
        self.site = _servidor(self)

    def _ler(self, caminho="/", maquina=None, **limites):
        valores = {"max_bytes": 1024 * 1024, "timeout": 10, "max_redirects": 1, **limites}
        return document_remote.ler_site(maquina or _Maquina(), self.site + caminho, dormir=lambda s: None, **valores)

    def test_pagina_volta_lida(self):
        lido = self._ler()
        self.assertEqual((lido.tipo, lido.extraido.titulo, lido.pdf), ("html", "Normas", None))
        self.assertEqual([u.texto for u in lido.extraido.unidades], ["Férias: 30 dias."])
        self.assertGreater(lido.tamanho, 50)

    def test_pdf_volta_inteiro_para_o_leitor_escolhido(self):
        lido = self._ler("/pdf")
        self.assertEqual((lido.tipo, lido.extraido), ("pdf", None))
        self.assertTrue(lido.pdf.startswith(b"%PDF-"))
        self.assertEqual(lido.tamanho, len(lido.pdf))

    def test_falhas_tem_as_mensagens_do_lion(self):
        casos = {
            "/nada": "O site respondeu com erro 404.",
            "/grande": "A página passa do limite de 1 MB.",
            "/vazia": "O site devolveu uma página vazia.",
            "/volta": "O site redirecionou vezes demais.",
        }
        for caminho, texto in casos.items():
            with self.subTest(caminho=caminho):
                with self.assertRaises(site_download.SiteFalhou) as erro:
                    self._ler(caminho)
                self.assertEqual(str(erro.exception), texto)
        with self.assertRaises(extracao.TipoRecusado):
            self._ler("/binario")

    def test_site_fora_do_ar(self):
        with self.assertRaisesRegex(site_download.SiteFalhou, "Não foi possível acessar o site"):
            document_remote.ler_site(_Maquina(), "http://127.0.0.1:1/", max_bytes=1024, timeout=3, max_redirects=0)

    def test_tempo_do_pedido_cobre_os_redirecionamentos(self):
        maquina = _Maquina()
        self._ler(maquina=maquina, timeout=30, max_redirects=5)
        self.assertGreaterEqual(maquina.tempos[0], 30 * 6)

    def test_endereco_vai_como_segredo_e_nao_na_configuracao(self):
        maquina = _Maquina()
        self._ler(maquina=maquina)
        self.assertNotIn("127.0.0.1", json.dumps(maquina.pedidos[0]["config"]))


class _NaMaquina(kb._Base):
    def setUp(self):
        super().setUp()
        _pasta_de_pacotes(self)
        sources.baixar = BAIXAR_DE_VERDADE
        self.db.query(BaboonAssistantDefaults).delete()
        self.db.commit()
        self.normas = self._base(papeis=[(self.vendas.id, "contribuir")])
        self.maquina = _Maquina()
        troca = mock.patch.object(pdf_remote, "criar_executor", lambda db: self.maquina)
        troca.start()
        self.addCleanup(troca.stop)

    def _arquivo(self, nome="a.txt", conteudo=b"texto"):
        return conhecimento.adicionar_arquivo(self.db, self.bruno, self.normas.id, nome, conteudo).id

    def _doc(self, ident) -> BaboonKnowledgeDocument:
        self.db.expire_all()
        return self.db.get(BaboonKnowledgeDocument, ident)

    def _passar_o_tempo(self, ident):
        self._doc(ident).next_attempt_at = service._utcnow() - timedelta(seconds=1)
        self.db.commit()


class ProcessamentoTests(_NaMaquina):
    def test_sem_nada_escolhido_a_leitura_e_na_maquina(self):
        self.assertEqual(service.obter_configuracoes(self.db)["pdf_reader_location"], "cheetah")
        ident = self._arquivo("a.docx", kb.docx_falso(["Férias"]))
        with mock.patch.object(extracao, "extrair", side_effect=AssertionError("leu no Lion")):
            processamento.processar_proximo(self.db)
        self.assertEqual((self._doc(ident).status, self._doc(ident).chunk_count), ("pronta", 1))

    def test_instalacao_que_ja_existia_continua_no_lion(self):
        self.db.add(BaboonAssistantDefaults(id=1, pdf_reader_location="lion"))
        self.db.commit()
        self.assertEqual(service.obter_configuracoes(self.db)["pdf_reader_location"], "lion")
        ident = self._arquivo()
        processamento.processar_proximo(self.db)
        self.assertEqual((self._doc(ident).status, self.maquina.pedidos), ("pronta", []))

    def test_site_e_baixado_pela_maquina(self):
        site = _servidor(self)
        doc = conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, site + "/")
        with mock.patch.object(processamento, "baixar_site", side_effect=AssertionError("baixou no Lion")):
            processamento.processar_proximo(self.db)
        doc = self._doc(doc.id)
        self.assertEqual((doc.status, doc.title, doc.content_type), ("pronta", "Normas", "html"))

    def test_site_que_devolve_pdf_usa_o_leitor_escolhido(self):
        site = _servidor(self)
        doc = conhecimento.adicionar_site(self.db, self.bruno, self.normas.id, site + "/pdf")
        lido = extracao.Extraido(None, [extracao.Unidade("página", 1, "Saldo")])
        with mock.patch.object(pdf_remote, "ler_pdf", return_value=lido) as leitor:
            processamento.processar_proximo(self.db)
        self.assertTrue(leitor.call_args.args[2].startswith(b"%PDF-"))
        self.assertEqual((self._doc(doc.id).status, self._doc(doc.id).content_type), ("pronta", "pdf"))

    def test_sem_maquina_espera_e_le_quando_ela_volta(self):
        ident = self._arquivo()
        for _ in range(5):
            self.maquina.falhas = ["sem_maquina_ia"]
            self.assertTrue(processamento.processar_proximo(self.db))
            doc = self._doc(ident)
            self.assertEqual((doc.status, doc.attempts), ("pendente", 0))
            self.assertIn("Esperando uma máquina de IA", doc.status_detail)
            # Antes da hora, ninguém pega de novo.
            self.assertFalse(processamento.processar_proximo(self.db))
            self._passar_o_tempo(ident)
        processamento.processar_proximo(self.db)
        doc = self._doc(ident)
        self.assertEqual((doc.status, doc.status_detail, doc.next_attempt_at), ("pronta", None, None))

    def test_quem_espera_nao_segura_os_outros(self):
        primeiro = self._arquivo("a.txt", b"um")
        self.maquina.falhas = ["sem_maquina_ia"]
        processamento.processar_proximo(self.db)
        segundo = self._arquivo("b.txt", b"dois")
        processamento.processar_proximo(self.db)
        self.assertEqual((self._doc(primeiro).status, self._doc(segundo).status), ("pendente", "pronta"))

    def test_maquina_que_nao_responde_tem_tres_chances(self):
        ident = self._arquivo()
        for esperado in ("pendente", "pendente", "falha"):
            self.maquina.falhas = ["device_indisponivel"]
            processamento.processar_proximo(self.db)
            self.assertEqual(self._doc(ident).status, esperado)
            self._passar_o_tempo(ident)

    def test_reprocessar_nao_espera_a_hora(self):
        ident = self._arquivo()
        self.maquina.falhas = ["sem_maquina_ia"]
        processamento.processar_proximo(self.db)
        conhecimento.reprocessar_documento(self.db, self.bruno, ident)
        self.assertIsNone(self._doc(ident).next_attempt_at)
        processamento.processar_proximo(self.db)
        self.assertEqual(self._doc(ident).status, "pronta")

    def test_documento_que_espera_nao_prende_o_worker_na_fila(self):
        self._arquivo()
        self.maquina.cheios = 10_000
        relogio = iter(range(0, 1_000_000))
        with mock.patch.object(pdf_remote.time, "monotonic", lambda: next(relogio)), \
             mock.patch.object(pdf_remote.time, "sleep") as dormir:
            processamento.processar_proximo(self.db)
        self.assertLessEqual(dormir.call_count, 60)

    def test_leitor_externo_sem_maquina_tambem_espera(self):
        for erro in (ai_provider.ProviderError("sem_maquina_ia"), ai_provider.ProviderError("maquinas_ia_ocupadas"),
                     ai_remote._erro_do_device("device_indisponivel")):
            with self.subTest(erro=erro.code):
                self.assertIsInstance(
                    pdf_reading._indisponivel(erro), (pdf_remote.SemMaquinaDeIA, pdf_remote.MaquinaNaoRespondeu))
        self.assertNotIsInstance(
            pdf_reading._indisponivel(ai_provider.ProviderError("tempo_ia")),
            (pdf_remote.SemMaquinaDeIA, pdf_remote.MaquinaNaoRespondeu))


class AnexoTests(ca._ComAnexos):
    def test_no_chat_o_aviso_e_na_hora(self):
        self.db.query(BaboonAssistantDefaults).delete()
        self.db.commit()
        _pasta_de_pacotes(self)
        sources.baixar = BAIXAR_DE_VERDADE
        with mock.patch.object(source_remote, "listar_devices_ia", return_value=[]):
            with self.assertRaises(service.AssistantServiceError) as erro:
                self._anexar()
        self.assertEqual(erro.exception.status_code, 502)
        self.assertIn("Nenhuma máquina de IA", erro.exception.message)


if __name__ == "__main__":
    unittest.main()
