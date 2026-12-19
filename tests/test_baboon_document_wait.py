"""Leitor externo que responde depois: enviar, esperar e buscar o resultado.

- A seção "espera" do molde diz onde acompanhar; nenhum serviço é fixo.
- Vale igual saindo do Lion e de uma máquina de IA (uma execução só).
- A chave só vai ao mesmo endereço (esquema, host e porta) do provedor.

Tudo com servidor local falso e valores falsos.
"""

import ast
import http.server
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import test_baboon_document_provider as dp

from baboon import ai_provider, ai_remote, document_provider, document_wait, knowledge_processing, pdf_reading
from baboon import assistants_service as service
from baboon import document_template as molde_doc
from baboon.provider_template import MoldeInvalido

CHAVE = dp.CHAVE
PRONTO = {"status": "succeeded", "analyzeResult": {"content": "Saldo: 12 dias."}}


def molde_com_espera(**espera) -> dict:
    secao = {
        "cabecalho": "Operation-Location", "status": "status", "pronto": ["succeeded"], "falhou": ["failed"],
        "intervalo_segundos": 1, "tempo_maximo_segundos": 600,
    }
    secao.update(espera)
    secao = {k: v for k, v in secao.items() if v is not None}
    return dp.molde_documentos(
        resposta={"texto": "analyzeResult.content", "erro_mensagem": "error.message"}, espera=secao)


def por_id(**espera) -> dict:
    return molde_com_espera(cabecalho=None, caminho="/jobs/{id}", id="job.id", **espera)


class MoldeComEsperaTests(unittest.TestCase):
    def _recusa(self, molde, texto, **kw):
        with self.assertRaisesRegex(MoldeInvalido, texto):
            molde_doc.validar_molde(molde, **kw)

    def test_as_tres_formas_de_achar_o_endereco_passam(self):
        for molde in (molde_com_espera(), molde_com_espera(cabecalho=None, campo="urls.get"),
                      por_id(resultado="/jobs/{id}/result?formato=json")):
            with self.subTest(espera=molde["espera"]):
                self.assertIs(molde_doc.validar_molde(molde), molde)

    def test_tempos_sao_opcionais(self):
        molde_doc.validar_molde(molde_com_espera(intervalo_segundos=None, tempo_maximo_segundos=None))

    def test_caminho_do_pedido_aceita_dois_pontos(self):
        molde = molde_com_espera()
        molde["pedido"]["caminho"] = "/documentModels/prebuilt-read:analyze?api-version=2024-11-30"
        molde_doc.validar_molde(molde)

    def test_precisa_de_uma_forma_e_so_uma(self):
        self._recusa(molde_com_espera(cabecalho=None), "espera")
        self._recusa(molde_com_espera(campo="url"), "espera")

    def test_campos_errados_dizem_qual(self):
        for mudanca, texto in (
            ({"inventado": 1}, "espera.inventado"), ({"status": None}, "espera.status"),
            ({"status": "a[*].b"}, "espera.status"), ({"pronto": []}, "espera.pronto"),
            ({"pronto": "ok"}, "espera.pronto"), ({"falhou": [1]}, "espera.falhou"),
            ({"falhou": ["Succeeded"]}, "espera.falhou"), ({"cabecalho": "a b"}, "espera.cabecalho"),
            ({"id": "id"}, "espera.id"), ({"resultado": "/x/{id}"}, "espera.resultado"),
            ({"intervalo_segundos": 0}, "espera.intervalo_segundos"),
            ({"intervalo_segundos": True}, "espera.intervalo_segundos"),
            ({"tempo_maximo_segundos": 999999}, "espera.tempo_maximo_segundos"),
        ):
            with self.subTest(mudanca=mudanca):
                self._recusa(molde_com_espera(**mudanca), texto)
        self._recusa(dp.molde_documentos(espera="sim"), "espera")

    def test_caminho_precisa_do_id_e_nao_escapa_do_endereco(self):
        for caminho in ("/jobs/1", "jobs/{id}", "//outro/{id}", "/../{id}", "/{chave}/{id}", "/{id}?k={chave}"):
            with self.subTest(caminho=caminho):
                self._recusa(molde_com_espera(cabecalho=None, caminho=caminho, id="id"), "espera.caminho")
        self._recusa(molde_com_espera(cabecalho=None, caminho="/jobs/{id}"), "espera.id")

    def test_espera_nao_aceita_variaveis(self):
        self._recusa(molde_com_espera(pronto=["{{modelo}}"]), "espera")


class _Servico:
    """Serviço falso: cada chamada consome a próxima resposta da rota."""

    def __init__(self):
        self.rotas: dict[str, list] = {}
        self.recebidos: list[dict] = []
        dono = self

        class Tratador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                return None

            def _responder(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                dono.recebidos.append({
                    "metodo": self.command, "caminho": self.path, "corpo": self.rfile.read(tamanho),
                    "chave": self.headers.get("Authorization"),
                    "tipo": self.headers.get("Content-Type"),
                })
                fila = dono.rotas.get(self.path) or [(404, {}, {})]
                status, cabecalhos, corpo = fila.pop(0) if len(fila) > 1 else fila[0]
                conteudo = json.dumps(corpo).encode()
                self.send_response(status)
                for nome, valor in cabecalhos.items():
                    self.send_header(nome, valor)
                self.send_header("Content-Length", str(len(conteudo)))
                self.end_headers()
                self.wfile.write(conteudo)

            do_POST = _responder
            do_GET = _responder

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Tratador)
        self.http.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


class _Maquina:
    """Executor falso que roda o fonte.py do pacote, como o Cheetah."""

    db = None

    def __init__(self):
        self.execucoes: list[dict] = []
        _, conteudo = document_wait.pacote()
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            codigo = arquivo.read("fonte.py").decode("utf-8")
        self.fonte = {"__name__": "fonte"}
        exec(compile(codigo, "fonte.py", "exec"), self.fonte)

    def todos_cheios(self):
        return False

    def __call__(self, sha256, pedido, timeout, limite_saida):
        self.execucoes.append({"sha256": sha256, "timeout": timeout, "config": pedido["config"]})
        pedido = json.loads(json.dumps(pedido))
        nome, conteudo = self.fonte["baixar"](
            pedido["referencia"], {"config": pedido["config"], "credencial": pedido["credencial"]})
        return json.dumps({"ok": True, "nome": nome, "tamanho": len(conteudo)}).encode() + b"\n" + conteudo


class _Esperas:
    """Os mesmos casos nos dois lugares de onde o pedido sai."""

    def setUp(self):
        self.servico = _Servico()
        self.addCleanup(self.servico.fechar)
        self._aceitar()

    def _aceitar(self, status=202, cabecalhos=None, corpo=None):
        if cabecalhos is None:
            cabecalhos = {"Operation-Location": f"{self.servico.base}/op/1?v=1"}
        self.servico.rotas["/ocr"] = [(status, cabecalhos, corpo or {})]

    def _ler(self, molde=None, **kw):
        molde = molde or molde_com_espera(intervalo_segundos=0.01)
        return document_provider.ler_pdf(
            molde, CHAVE, "ocr-1", self.servico.base, b"%PDF-falso", transport=self.transporte(), **kw)

    def _erro(self, molde=None):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._ler(molde)
        return erro.exception

    def _caminhos(self):
        return [(r["metodo"], r["caminho"]) for r in self.servico.recebidos]

    def test_envia_espera_e_devolve_o_texto(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"status": "notStarted"}), (200, {}, {"status": "running"}),
                                           (200, {}, PRONTO)]
        lido = self._ler()
        self.assertEqual([u.texto for u in lido.unidades], ["Saldo: 12 dias."])
        self.assertEqual(self._caminhos(), [("POST", "/ocr")] + [("GET", "/op/1?v=1")] * 3)
        self.assertEqual({r["chave"] for r in self.servico.recebidos}, {f"Bearer {CHAVE}"})
        self.assertEqual(json.loads(self.servico.recebidos[0]["corpo"])["model"], "ocr-1")
        self.assertEqual(self.servico.recebidos[0]["tipo"], "application/json")

    def test_endereco_num_campo_da_resposta_e_relativo(self):
        self._aceitar(200, {}, {"urls": {"get": "/op/7"}})
        self.servico.rotas["/op/7"] = [(200, {}, PRONTO)]
        lido = self._ler(molde_com_espera(cabecalho=None, campo="urls.get", intervalo_segundos=0.01))
        self.assertEqual(lido.unidades[0].texto, "Saldo: 12 dias.")

    def test_id_e_resultado_em_outro_caminho(self):
        self._aceitar(200, {}, {"job": {"id": "a/b"}})
        self.servico.rotas["/jobs/a%2Fb"] = [(200, {}, {"status": "SUCCEEDED"})]
        self.servico.rotas["/jobs/a%2Fb/result"] = [(200, {}, PRONTO)]
        lido = self._ler(por_id(intervalo_segundos=0.01, resultado="/jobs/{id}/result"))
        self.assertEqual(lido.unidades[0].texto, "Saldo: 12 dias.")

    def test_pronto_no_fim_do_prazo_ainda_busca_o_resultado(self):
        self._aceitar(200, {}, {"job": {"id": 1}})
        self.servico.rotas["/jobs/1"] = [(200, {}, {"status": "succeeded"})]
        self.servico.rotas["/jobs/1/result"] = [(503, {}, {}), (200, {}, PRONTO)]
        lido = self._ler(por_id(intervalo_segundos=0.3, tempo_maximo_segundos=0.31, resultado="/jobs/{id}/result"))
        self.assertEqual(lido.unidades[0].texto, "Saldo: 12 dias.")

    def test_id_que_sobe_de_pasta_e_recusado(self):
        self._aceitar(200, {}, {"job": {"id": ".."}})
        self.assertEqual(self._erro(por_id(intervalo_segundos=0.01)).code, "espera_sem_endereco")
        self.assertEqual(len(self.servico.recebidos), 1)

    def test_chave_nao_vai_para_outro_endereco(self):
        porta = self.servico.http.server_address[1]
        for outro in ("https://outro.exemplo.test/op/1", f"http://localhost:{porta}/op/1",
                      f"https://127.0.0.1:{porta}/op/1", f"http://127.0.0.1:{porta + 1}/op/1",
                      f"http://x@127.0.0.1:{porta}/op/1", "file:///c:/x"):
            with self.subTest(outro=outro):
                self.servico.recebidos.clear()
                self._aceitar(cabecalhos={"Operation-Location": outro})
                self.assertEqual(self._erro().code, "espera_outro_endereco")
                self.assertEqual(self._caminhos(), [("POST", "/ocr")])

    def test_nao_segue_redirecionamento(self):
        self.servico.rotas["/op/1?v=1"] = [(302, {"Location": f"{self.servico.base}/op/2"}, {})]
        self.servico.rotas["/op/2"] = [(200, {}, PRONTO)]
        self.assertEqual(self._erro().code, "espera_recusada")
        self.assertNotIn(("GET", "/op/2"), self._caminhos())

    def test_resposta_sem_endereco_aponta_o_molde(self):
        self._aceitar(cabecalhos={})
        erro = self._erro()
        self.assertEqual((erro.code, erro.detalhe), ("espera_sem_endereco", "espera.cabecalho"))

    def test_resposta_sem_status_aponta_o_molde(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"outro": 1})]
        erro = self._erro()
        self.assertEqual((erro.code, erro.detalhe), ("espera_sem_status", "espera.status"))

    def test_leitura_que_falhou_no_servico_mostra_o_motivo(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"status": "failed", "error": {"message": f"PDF ruim {CHAVE}"}})]
        erro = self._erro()
        self.assertEqual(erro.code, "espera_falhou")
        self.assertIn("PDF ruim", erro.mensagem)
        self.assertNotIn(CHAVE, erro.mensagem)

    def test_para_no_tempo_maximo(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"status": "running"})]
        inicio = time.monotonic()
        erro = self._erro(molde_com_espera(intervalo_segundos=0.05, tempo_maximo_segundos=0.4))
        self.assertEqual(erro.code, "espera_tempo")
        self.assertLess(time.monotonic() - inicio, 10)

    def test_falha_passageira_na_consulta_nao_perde_a_leitura(self):
        self.servico.rotas["/op/1?v=1"] = [(503, {}, {}), (429, {}, {}), (200, {}, PRONTO)]
        self.assertEqual(self._ler().unidades[0].texto, "Saldo: 12 dias.")
        self.assertEqual(self._caminhos().count(("POST", "/ocr")), 1)

    def test_servico_fora_do_ar_na_consulta_desiste(self):
        self.servico.rotas["/op/1?v=1"] = [(503, {}, {})]
        self.assertEqual(self._erro().code, "provedor_indisponivel")

    def test_envio_recusado_usa_o_erro_de_sempre(self):
        for status, codigo in ((401, "chave_invalida"), (400, "pedido_recusado")):
            with self.subTest(status=status):
                self._aceitar(status, {}, {"error": {"message": "x"}})
                self.assertEqual(self._erro().code, codigo)

    def test_respeita_o_retry_after(self):
        self._aceitar(cabecalhos={"Operation-Location": f"{self.servico.base}/op/1", "Retry-After": "1"})
        self.servico.rotas["/op/1"] = [(200, {}, PRONTO)]
        inicio = time.monotonic()
        self._ler()
        self.assertGreaterEqual(time.monotonic() - inicio, 0.9)

    def test_testar_conexao_tambem_espera(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"status": "running"}), (200, {}, PRONTO)]
        paginas = document_provider.testar_conexao(
            molde_com_espera(intervalo_segundos=0.01), CHAVE, "ocr-1", self.servico.base, transport=self.transporte())
        self.assertEqual(paginas, 1)


class EsperaPeloLionTests(_Esperas, unittest.TestCase):
    def transporte(self):
        return None


class EsperaPelaMaquinaTests(_Esperas, unittest.TestCase):
    def setUp(self):
        super().setUp()
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        troca = mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(pasta.name) / f"{sha}.zip")
        troca.start()
        self.addCleanup(troca.stop)
        self.maquina = _Maquina()

    def transporte(self):
        return ai_remote.TransporteNaMaquina(
            self.maquina, prazo_final=time.monotonic() + 60, limite_resposta=1000,
            limite_pedido=ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES)

    def test_uma_execucao_so_com_tempo_para_a_espera_toda(self):
        self.servico.rotas["/op/1?v=1"] = [(200, {}, {"status": "running"}), (200, {}, PRONTO)]
        self._ler(molde_com_espera(intervalo_segundos=0.01, tempo_maximo_segundos=1200))
        self.assertEqual(len(self.maquina.execucoes), 1)
        self.assertEqual(self.maquina.execucoes[0]["sha256"], document_wait.pacote()[0])
        self.assertGreater(self.maquina.execucoes[0]["timeout"], 1200)
        # A chave e os endereços vão só na credencial.
        self.assertNotIn(CHAVE, json.dumps(self.maquina.execucoes[0]["config"]))

    def test_resposta_final_pode_passar_do_limite_de_uma_pergunta(self):
        grande = {"status": "succeeded", "analyzeResult": {"content": "x" * 5000}}
        self.servico.rotas["/op/1?v=1"] = [(200, {}, grande)]
        self.assertEqual(len(self._ler().unidades[0].texto), 5000)


class PacoteDaEsperaTests(unittest.TestCase):
    def test_so_biblioteca_padrao_e_sempre_igual(self):
        sha1, conteudo = document_wait.pacote()
        document_wait.pacote.cache_clear()
        self.assertEqual(document_wait.pacote()[0], sha1)
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            self.assertEqual(arquivo.namelist(), ["fonte.py"])
            codigo = arquivo.read("fonte.py")
        self.assertNotIn(b"\r", codigo)
        for no in ast.parse(codigo).body:
            modulos = [a.name for a in no.names] if isinstance(no, ast.Import) else (
                [no.module] if isinstance(no, ast.ImportFrom) else [])
            for modulo in modulos:
                self.assertIn(modulo.split(".")[0], sys.stdlib_module_names)


class ConfiguracaoDaEsperaTests(dp._ComLeitorExterno):
    def test_espera_longa_nao_conta_como_leitura_travada(self):
        self.leitor = self._salvar_leitor(
            name="Lento", template=molde_com_espera(tempo_maximo_segundos=1800))
        self.assertEqual(knowledge_processing._travado_apos(self.db), knowledge_processing.TRAVADO_APOS)
        self._ligar()
        self.assertGreater(knowledge_processing._travado_apos(self.db).total_seconds(),
                           1800 + knowledge_processing.FOLGA_DA_LEITURA_SEGUNDOS)

    def test_cada_erro_novo_tem_mensagem(self):
        for codigo in ("espera_sem_endereco", "espera_outro_endereco", "espera_sem_status", "espera_falhou",
                       "espera_tempo", "espera_recusada"):
            with self.subTest(codigo=codigo):
                self.assertIn(codigo, service.PROVIDER_ERROR_MESSAGES)

    def test_le_o_pdf_pela_configuracao(self):
        servico = _Servico()
        self.addCleanup(servico.fechar)
        servico.rotas["/ocr"] = [(202, {"Operation-Location": f"{servico.base}/op"}, {})]
        servico.rotas["/op"] = [(200, {}, PRONTO)]
        self.leitor = self._salvar_leitor(name="Lento", base_url=servico.base, template=molde_com_espera())
        self._ligar()
        lido = pdf_reading.extrair(self.db, "pdf", b"%PDF-falso")
        self.assertEqual(lido.unidades[0].texto, "Saldo: 12 dias.")


if __name__ == "__main__":
    unittest.main()
