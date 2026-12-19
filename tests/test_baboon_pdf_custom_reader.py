"""Leitor de PDF do próprio cliente, enviado em ZIP (leitor.py).

O leitor daqui é falso e só existe neste teste: o SAVANNAZ não traz
nenhum OCR pronto. O pacote roda como no Cheetah: extraído numa pasta
vazia e executado por outro Python com -I.
"""

import ast
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import test_baboon_chat_attachments as ca
import test_baboon_document_remote as dr
import test_baboon_knowledge_api as api_base
from test_baboon_pdf_readers import _pdf

from baboon import (
    ai_remote, knowledge_processing, pdf_custom, pdf_reading, pdf_remote, release_devices, source_remote, sources,
)
from baboon import assistants_service as service
from models import BaboonAssistantAuditEvent, BaboonPdfReaderPackage

LEITOR = '''
import os

def ler(arquivo, contexto):
    with open(arquivo, "rb") as f:
        inicio = f.read(5).decode()
    with open(os.path.join(contexto["pasta"], "rascunho.txt"), "w") as f:
        f.write("x")
    return [inicio + " " + os.path.basename(arquivo), "Férias"]
'''


def zip_do_leitor(codigo=LEITOR, requisitos=None, outros=(), **nomes) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as arquivo:
        if codigo is not None:
            arquivo.writestr(nomes.get("entrada", "leitor.py"), codigo)
        if requisitos is not None:
            arquivo.writestr("requirements.txt", requisitos)
        for nome, texto in outros:
            arquivo.writestr(nome, texto)
    return saida.getvalue()


class MontagemTests(unittest.TestCase):
    def _recusa(self, conteudo, trecho):
        with self.assertRaises(pdf_custom.LeitorRecusado) as erro:
            pdf_custom.montar(conteudo)
        self.assertIn(trecho, str(erro.exception))

    def test_pacote_guarda_os_arquivos_do_cliente_e_ganha_a_fonte(self):
        sha, conteudo = pdf_custom.montar(zip_do_leitor(requisitos="pypdf==7.4.1\n", outros=[("apoio/x.py", "A = 1\n")]))
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            self.assertEqual(sorted(arquivo.namelist()), ["apoio/x.py", "fonte.py", "leitor.py", "requirements.txt"])
            self.assertEqual(arquivo.read("leitor.py").decode(), LEITOR)
            fonte = arquivo.read("fonte.py")
        self.assertNotIn(b"\r", fonte)
        ast.parse(fonte, feature_version=(3, 9))
        self.assertEqual(len(sha), 64)

    def test_mesmo_zip_da_o_mesmo_codigo(self):
        enviado = zip_do_leitor()
        self.assertEqual(pdf_custom.montar(enviado), pdf_custom.montar(enviado))

    def test_recusas_do_zip(self):
        self._recusa(b"", "vazio")
        self._recusa(b"nada", "ZIP válido")
        self._recusa(zip_do_leitor(codigo=None, requisitos=""), "leitor.py na raiz")
        self._recusa(zip_do_leitor(entrada="pasta/leitor.py"), "leitor.py na raiz")
        self._recusa(zip_do_leitor(codigo="def ler(:"), "sintaxe")
        self._recusa(zip_do_leitor(outros=[("../fora.py", "")]), "caminhos inválidos")
        self._recusa(zip_do_leitor(requisitos="pypdf>=7\n"), "requirements.txt")

    def test_fonte_e_nome_reservado(self):
        for nome in ("fonte.py", "Fonte.PY", "fonte/__init__.py", "fonte.pyd"):
            with self.subTest(nome=nome):
                self._recusa(zip_do_leitor(outros=[(nome, "")]), "fonte")

    def test_funcao_ler_precisa_receber_arquivo_e_contexto(self):
        for codigo in (
            "def outra(a, b): pass", "def ler(arquivo): pass", "def ler(a, b, c): pass",
            "async def ler(arquivo, contexto): pass", "def ler(a, b, *, c): pass", "ler = 1",
        ):
            with self.subTest(codigo=codigo):
                self._recusa(zip_do_leitor(codigo=codigo), "ler(arquivo, contexto)")
        for codigo in ("def ler(a, b): pass", "def ler(a, b, c=1): pass", "def ler(*a): pass"):
            with self.subTest(codigo=codigo):
                pdf_custom.montar(zip_do_leitor(codigo=codigo))


class _MaquinaQueConta(dr._Maquina):
    """Como a máquina falsa, mas devolve o erro do código como o Cheetah."""

    def __call__(self, sha256, pedido, timeout, limite_saida):
        try:
            return super().__call__(sha256, pedido, timeout, limite_saida)
        except AssertionError:
            return json.dumps({"ok": False, "erro": "execucao", "tipo": "ValueError", "local": "leitor.py:3"}).encode() + b"\n"


class _ComPacotes(ca._ComAnexos):
    def setUp(self):
        super().setUp()
        dr._pasta_de_pacotes(self)
        sources.baixar = dr.BAIXAR_DE_VERDADE
        self.maquina = _MaquinaQueConta()
        troca = mock.patch.object(pdf_remote, "criar_executor", lambda db: self.maquina)
        troca.start()
        self.addCleanup(troca.stop)

    def _enviar(self, nome="Meu OCR", **kw):
        return pdf_custom.enviar(self.db, self.admin, name=nome, content=zip_do_leitor(**kw))

    def _eventos(self, evento):
        return self.db.query(BaboonAssistantAuditEvent).filter_by(event=evento).all()


class LeituraTests(_ComPacotes):
    def _ler(self, conteudo=None):
        return pdf_reading.extrair(self.db, "pdf", conteudo or _pdf(["a"]))

    def test_leitor_do_cliente_le_o_pdf_na_maquina(self):
        leitor = self._enviar()
        self._configurar(
            pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"],
            pdf_reader_timeout_seconds=900,
        )
        lido = self._ler()
        self.assertEqual([u.texto for u in lido.unidades], ["%PDF- documento.pdf", "Férias"])
        self.assertEqual(self.maquina.hashes, [leitor["sha256"]])
        self.assertEqual(self.maquina.tempos, [900])

    def test_tempo_configurado_vale_para_os_outros_leitores(self):
        self._configurar(pdf_reader_location="cheetah", pdf_reader="pypdf", pdf_reader_timeout_seconds=60)
        self._ler()
        self.assertEqual(self.maquina.tempos, [60])

    def test_pdf_temporario_e_apagado_mesmo_com_erro(self):
        for codigo, certo in ((LEITOR, True), ("def ler(a, b):\n    raise ValueError('segredo')\n", False)):
            with self.subTest(certo=certo), tempfile.TemporaryDirectory() as pasta, \
                    tempfile.TemporaryDirectory() as tmp:
                _, conteudo = pdf_custom.montar(zip_do_leitor(codigo=codigo))
                with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
                    arquivo.extractall(pasta)
                pedido = {"referencia": "pdf", "config": {}, "credencial": {
                    "documento": base64.b64encode(b"%PDF-1").decode()}}
                ambiente = {"SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "TEMP": tmp, "TMP": tmp, "TMPDIR": tmp}
                feito = subprocess.run(
                    [sys.executable, "-I", "-c", dr.RODAR, pasta], input=json.dumps(pedido).encode(),
                    capture_output=True, env=ambiente, timeout=60)
                self.assertEqual(feito.returncode == 0, certo, feito.stderr)
                self.assertEqual(os.listdir(tmp), [])

    def test_resposta_fora_do_formato(self):
        for retorno in ("'texto'", "[1]", "None", "[None]"):
            with self.subTest(retorno=retorno):
                leitor = self._enviar(nome=f"Leitor {retorno}", codigo=f"def ler(a, b):\n    return {retorno}\n")
                self._configurar(
                    pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
                with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
                    self._ler()
                self.assertIn("lista com o texto de cada página", str(erro.exception))

    def test_erro_no_codigo_do_cliente_nao_mostra_detalhe_a_quem_le(self):
        leitor = self._enviar(codigo="def ler(a, b):\n    raise ValueError('segredo')\n")
        self._configurar(pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
        with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
            self._ler()
        self.assertIn("leitor próprio", str(erro.exception))
        self.assertNotIn("segredo", str(erro.exception))

    def test_pacote_sumiu_do_servidor(self):
        leitor = self._enviar()
        self._configurar(pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
        ai_remote.caminho_pacote(leitor["sha256"]).write_bytes(b"outro")
        with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
            self._ler()
        self.assertIn("envie", str(erro.exception).lower())
        self.assertEqual(self.maquina.pedidos, [])


class CadastroTests(_ComPacotes):
    def _recusa(self, status, trecho, funcao, *args, **kw):
        with self.assertRaises(service.AssistantServiceError) as erro:
            funcao(*args, **kw)
        self.assertEqual(erro.exception.status_code, status)
        self.assertIn(trecho, erro.exception.message)

    def test_envio_fica_na_lista_e_na_auditoria(self):
        leitor = self._enviar()
        self.assertEqual(
            (leitor["name"], leitor["created_by"], leitor["in_use"]), ("Meu OCR", self.admin.username, False))
        self.assertGreater(leitor["size_bytes"], 0)
        self.assertEqual(pdf_custom.listar(self.db, self.admin), [leitor])
        evento, = self._eventos("pdf_reader.upload")
        self.assertEqual(evento.actor_user_id, self.admin.id)
        self.assertIn(leitor["sha256"], evento.detail)
        self.assertIn("Meu OCR", evento.detail)

    def test_recusas_do_envio(self):
        self._enviar()
        self._recusa(409, "já existe", self._enviar, nome="meu ocr", codigo="def ler(a, b): return []")
        self._recusa(409, "Meu OCR", self._enviar, nome="Outro")
        self._recusa(422, "nome", self._enviar, nome="  ")
        self._recusa(422, "leitor.py", self._enviar, nome="Outro", codigo=None)
        self.assertEqual(self.db.query(BaboonPdfReaderPackage).count(), 1)

    def test_escolher_o_leitor_proprio(self):
        leitor = self._enviar()
        self._recusa(422, "máquina de IA", self._configurar, pdf_reader_location="lion", pdf_reader="proprio",
                     pdf_reader_package_id=leitor["id"])
        for numero in (None, 999, True):
            self._recusa(422, "Leitor próprio", self._configurar, pdf_reader_location="cheetah",
                         pdf_reader="proprio", pdf_reader_package_id=numero)
        dados = self._configurar(
            pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
        self.assertEqual((dados["pdf_reader"], dados["pdf_reader_package_id"]), ("proprio", leitor["id"]))
        self.assertTrue(pdf_custom.listar(self.db, self.admin)[0]["in_use"])
        self.assertTrue(any(leitor["sha256"] in (e.detail or "") for e in self._eventos("settings.update")))
        dados = self._configurar(pdf_reader="pypdf")
        self.assertIsNone(dados["pdf_reader_package_id"])

    def test_tempo_de_leitura_fora_da_faixa(self):
        self.assertEqual(service.obter_configuracoes(self.db)["pdf_reader_timeout_seconds"], 300)
        for valor in (5, 1201, True):
            self._recusa(422, "Tempo para ler um PDF", self._configurar, pdf_reader_timeout_seconds=valor)

    def test_excluir(self):
        leitor = self._enviar()
        self._configurar(pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
        self._recusa(409, "em uso", pdf_custom.excluir, self.db, self.admin, leitor["id"])
        self._configurar(pdf_reader="pypdf")
        arquivo = ai_remote.caminho_pacote(leitor["sha256"])
        self.assertTrue(arquivo.exists())
        pdf_custom.excluir(self.db, self.admin, leitor["id"])
        self.assertEqual(pdf_custom.listar(self.db, self.admin), [])
        self.assertFalse(arquivo.exists())
        self.assertIn(leitor["sha256"], self._eventos("pdf_reader.delete")[0].detail)
        self._recusa(404, "não encontrado", pdf_custom.excluir, self.db, self.admin, leitor["id"])

    def test_teste_do_leitor(self):
        leitor = self._enviar()
        feito = pdf_custom.testar(self.db, self.admin, leitor["id"], _pdf(["a"]))
        self.assertEqual((feito["ok"], feito["pages"], feito["error"]), (True, 2, None))
        self.assertIn("Férias", feito["preview"])
        self.assertEqual(self._eventos("pdf_reader.test")[0].outcome, "allowed")
        self._recusa(422, "PDF", pdf_custom.testar, self.db, self.admin, leitor["id"], b"texto")

    def test_teste_mostra_tipo_e_linha_do_erro(self):
        leitor = self._enviar(codigo="def ler(a, b):\n    raise ValueError('segredo')\n")
        feito = pdf_custom.testar(self.db, self.admin, leitor["id"], _pdf(["a"]))
        self.assertEqual((feito["ok"], feito["pages"], feito["preview"]), (False, 0, ""))
        self.assertEqual(feito["error_detail"], "ValueError em leitor.py:3")
        self.assertNotIn("segredo", json.dumps(feito))
        self.assertEqual(self._eventos("pdf_reader.test")[0].outcome, "error")

    def test_preparo_da_maquina_inclui_o_leitor_escolhido(self):
        leitor = self._enviar()
        self._configurar(pdf_reader_location="cheetah", pdf_reader="proprio", pdf_reader_package_id=leitor["id"])
        _, opcionais = release_devices.pacotes_da_versao(self.db, {})
        self.assertIn(leitor["sha256"], opcionais)

    def test_leitura_longa_ainda_viva_nao_conta_como_travada(self):
        self.assertEqual(knowledge_processing._travado_apos(self.db), knowledge_processing.TRAVADO_APOS)
        self._configurar(pdf_reader_timeout_seconds=1200)
        # Fila, primeira instalação na máquina e a leitura inteira.
        minimo = knowledge_processing.FILA_DA_MAQUINA_SEGUNDOS + source_remote.INSTALL_TIMEOUT_SECONDS + 1200
        self.assertGreater(knowledge_processing._travado_apos(self.db).total_seconds(), minimo)

    def test_lion_com_leitor_proprio_explica(self):
        config = pdf_reading.configuracao(self.db) | {"pdf_reader_location": "lion", "pdf_reader": "proprio"}
        with mock.patch.object(pdf_reading, "configuracao", lambda db: config):
            with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
                pdf_reading.extrair(self.db, "pdf", _pdf(["a"]))
        self.assertIn("só roda na máquina de IA", str(erro.exception))

    def test_tela_nao_recebe_limite_de_combinacao_que_nao_existe(self):
        opcoes = {(t["location"], t["reader"]) for t in pdf_reading.tetos()}
        self.assertIn(("cheetah", "proprio"), opcoes)
        self.assertNotIn(("lion", "proprio"), opcoes)

    def test_excluir_mantem_o_arquivo_que_uma_fonte_usa(self):
        leitor = self._enviar()
        with mock.patch.object(pdf_custom, "_usado_por_fonte", lambda db, sha: True):
            pdf_custom.excluir(self.db, self.admin, leitor["id"])
        self.assertTrue(ai_remote.caminho_pacote(leitor["sha256"]).exists())


class RotasTests(api_base._Api):
    ROTA = api_base.PREFIXO + "/admin/pdf-readers"

    def setUp(self):
        super().setUp()
        dr._pasta_de_pacotes(self)
        sources.baixar = dr.BAIXAR_DE_VERDADE
        troca = mock.patch.object(pdf_remote, "criar_executor", lambda db: dr._Maquina())
        troca.start()
        self.addCleanup(troca.stop)

    def _enviar(self, conteudo=None):
        return self.cliente.post(
            self.ROTA, data={"name": "Meu OCR"}, files={"file": ("ocr.zip", conteudo or zip_do_leitor())})

    def test_envia_lista_testa_e_exclui(self):
        enviado = self._como(self.admin) and self._enviar()
        self.assertEqual(enviado.status_code, 201, enviado.text)
        leitor = enviado.json()
        self.assertEqual(self.cliente.get(self.ROTA).json(), [leitor])
        feito = self.cliente.post(f"{self.ROTA}/{leitor['id']}/test", files={"file": ("a.pdf", _pdf(["a"]))})
        self.assertEqual(feito.status_code, 200, feito.text)
        self.assertEqual((feito.json()["ok"], feito.json()["pages"]), (True, 2))
        self.assertEqual(self._enviar().status_code, 409)
        self.assertEqual(self.cliente.delete(f"{self.ROTA}/{leitor['id']}").status_code, 200)
        self.assertEqual(self.cliente.get(self.ROTA).json(), [])

    def test_zip_ruim_e_recusado_com_explicacao(self):
        self._como(self.admin)
        resposta = self._enviar(b"nada")
        self.assertEqual(resposta.status_code, 422)
        self.assertIn("ZIP", resposta.json()["detail"])

    def test_so_quem_gerencia(self):
        self._como(self.ana)
        self.assertEqual(self._enviar().status_code, 403)
        self.assertEqual(self.cliente.get(self.ROTA).status_code, 403)
        self.assertEqual(self.cliente.delete(f"{self.ROTA}/1").status_code, 403)
        self.assertEqual(
            self.cliente.post(f"{self.ROTA}/1/test", files={"file": ("a.pdf", b"%PDF-")}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
