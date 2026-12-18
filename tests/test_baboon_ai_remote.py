"""Chamada à IA feita pela máquina de IA (Cheetah), não pelo Lion.

O Lion monta o pedido com o molde, como antes; um transporte troca o
envio direto por uma execução do pacote interno no Device de IA. O
pacote é um fonte.py só com a biblioteca padrão. Aqui ele roda neste
processo contra um servidor HTTP local, com valores falsos. Moldes de
sessão (ChatGPT Agents) continuam saindo do Lion.
"""

import hashlib
import http.server
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

import httpx2

from baboon import ai_provider, ai_remote, provider_template, source_remote, sources
from baboon import assistants_service as service
from baboon.sources import SourceError
from tests import test_baboon_assistants as base_assistentes

CHAVE_FALSA = "sk-falsa-teste-123"


# ------------------------------------------------------------ servidor local

class _Servidor:
    """Servidor HTTP local. `rotas` diz o que cada caminho devolve."""

    def __init__(self):
        self.recebidos: list[dict] = []
        self.rotas: dict[str, tuple] = {}
        servidor = self

        class Tratador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                corpo = self.rfile.read(tamanho)
                servidor.recebidos.append({
                    "caminho": self.path, "cabecalhos": dict(self.headers.items()), "corpo": corpo,
                    "metodo": self.command,
                })
                status, cabecalhos, conteudo, demora = servidor.rotas.get(
                    self.path.split("?", 1)[0], (404, {}, b"{}", 0),
                )
                if demora:
                    time.sleep(demora)
                self.send_response(status)
                for nome, valor in cabecalhos.items():
                    self.send_header(nome, valor)
                self.send_header("Content-Length", str(len(conteudo)))
                self.end_headers()
                self.wfile.write(conteudo)

            do_PUT = do_POST
            do_DELETE = do_POST
            do_PATCH = do_POST

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Tratador)
        self.http.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.http.server_address[1]}"
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


def _fonte_carregada() -> dict:
    """Carrega o fonte.py do pacote como o Cheetah faria (só o módulo)."""

    nomes, conteudo = ai_remote.pacote_da_ia()
    with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
        codigo = arquivo.read("fonte.py").decode("utf-8")
    espaco: dict = {"__name__": "fonte"}
    exec(compile(codigo, "fonte.py", "exec"), espaco)
    return espaco


class _CheetahDeVerdade:
    """Executor falso que roda o fonte.py do pacote e embala a saída
    como o runner do Cheetah (cabeçalho JSON + bytes)."""

    def __init__(self):
        self.fonte = _fonte_carregada()
        self.pedidos: list[dict] = []
        self.timeouts: list[float] = []
        self.falhas: list = []

    def __call__(self, sha256, pedido, timeout, limite_saida):
        self.pedidos.append(pedido)
        self.timeouts.append(timeout)
        if self.falhas:
            falha = self.falhas.pop(0)
            if falha is not None:
                raise falha
        nome, conteudo = self.fonte["baixar"](
            pedido["referencia"], {"config": pedido["config"], "credencial": pedido["credencial"]},
        )
        if len(conteudo) > pedido["limite_bytes"]:
            return json.dumps({"ok": False, "erro": "arquivo_grande"}).encode() + b"\n"
        cabecalho = {"ok": True, "nome": nome, "tamanho": len(conteudo)}
        return json.dumps(cabecalho).encode() + b"\n" + conteudo

    def todos_cheios(self) -> bool:
        return False


class _Relogio:
    def __init__(self):
        self.agora = 1000.0
        self.dormidas: list[float] = []

    def __call__(self):
        return self.agora

    def dormir(self, segundos):
        self.dormidas.append(segundos)
        self.agora += segundos


class _ComServidor(unittest.TestCase):
    def setUp(self):
        self.servidor = _Servidor()
        self.addCleanup(self.servidor.fechar)
        # Proxy do Windows/ambiente fora do teste: só o servidor local.
        patch = mock.patch.object(urllib.request, "getproxies", lambda: {})
        patch.start()
        self.addCleanup(patch.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        pasta = Path(self.tmp.name)
        patch = mock.patch.object(ai_remote, "caminho_pacote", lambda sha: pasta / f"{sha}.zip")
        patch.start()
        self.addCleanup(patch.stop)
        self.cheetah = _CheetahDeVerdade()
        self.relogio = _Relogio()

    def _transporte(self, prazo=150.0, limite=1024 * 1024, executor=None):
        return ai_remote.TransporteNaMaquina(
            executor or self.cheetah, prazo_final=self.relogio() + prazo, limite_resposta=limite,
            relogio=self.relogio, dormir=self.relogio.dormir, aleatorio=lambda: 0.0,
        )

    def _post(self, transporte, caminho="/v1/chat", timeout=60.0, **kwargs):
        with httpx2.Client(transport=transporte, timeout=httpx2.Timeout(timeout, connect=10.0)) as cliente:
            return cliente.post(self.servidor.base + caminho, **kwargs)


# ------------------------------------------------------------ pacote

class PacoteTests(unittest.TestCase):
    def test_pacote_e_sempre_o_mesmo(self):
        sha1, conteudo1 = ai_remote.pacote_da_ia()
        sha2, conteudo2 = ai_remote.pacote_da_ia()
        self.assertEqual(conteudo1, conteudo2)
        self.assertEqual(sha1, hashlib.sha256(conteudo1).hexdigest())
        with zipfile.ZipFile(io.BytesIO(conteudo1)) as arquivo:
            self.assertEqual(arquivo.namelist(), ["fonte.py"])

    def test_fonte_so_usa_a_biblioteca_padrao(self):
        _, conteudo = ai_remote.pacote_da_ia()
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            codigo = arquivo.read("fonte.py").decode("utf-8")
        importados = {
            linha.split()[1].split(".")[0]
            for linha in codigo.splitlines()
            if linha.startswith(("import ", "from "))
        }
        self.assertLessEqual(importados, {"gzip", "io", "json", "socket", "ssl", "urllib"})
        self.assertIn("def baixar(", codigo)

    def test_grava_o_pacote_uma_vez_no_lugar_dos_pacotes(self):
        with tempfile.TemporaryDirectory() as pasta:
            with mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(pasta) / "packages" / f"{sha}.zip"):
                sha = ai_remote.garantir_pacote()
                caminho = Path(pasta) / "packages" / f"{sha}.zip"
                self.assertEqual(hashlib.sha256(caminho.read_bytes()).hexdigest(), sha)
                antes = caminho.stat().st_mtime_ns
                self.assertEqual(ai_remote.garantir_pacote(), sha)
                self.assertEqual(caminho.stat().st_mtime_ns, antes)
                self.assertEqual(sorted(p.name for p in caminho.parent.iterdir()), [caminho.name])


# ------------------------------------------------------------ fonte.py

class FonteNaMaquinaTests(_ComServidor):
    def _baixar(self, caminho="/v1/chat", tempo=10, limite=1024 * 1024, cabecalhos=None, url=None):
        return self.cheetah.fonte["baixar"]("ia", {
            "config": {"corpo": {"pergunta": "férias"}, "tempo": tempo, "limite": limite},
            "credencial": {"url": url or self.servidor.base + caminho, "cabecalhos": cabecalhos or {}},
        })

    def _ler(self, saida):
        nome, conteudo = saida
        linha, _, corpo = conteudo.partition(b"\n")
        return nome, json.loads(linha), corpo

    def test_envia_corpo_e_cabecalhos_e_devolve_status_e_corpo(self):
        self.servidor.rotas["/v1/chat"] = (200, {"Content-Type": "application/json"}, b'{"ok": 1}', 0)
        nome, cabecalho, corpo = self._ler(self._baixar(cabecalhos={"Authorization": f"Bearer {CHAVE_FALSA}"}))
        self.assertEqual(cabecalho["status"], 200)
        self.assertEqual(corpo, b'{"ok": 1}')
        recebido = self.servidor.recebidos[0]
        self.assertEqual(recebido["cabecalhos"]["Authorization"], f"Bearer {CHAVE_FALSA}")
        self.assertEqual(json.loads(recebido["corpo"]), {"pergunta": "férias"})
        self.assertNotIn(CHAVE_FALSA, nome)

    def test_put_leva_o_corpo_json(self):
        # Banco de vetores HTTP grava com PUT: o corpo tem que chegar.
        self.servidor.rotas["/colecoes/x/pontos"] = (200, {}, b'{"ok": true}', 0)
        self.cheetah.fonte["baixar"]("ia", {
            "config": {"corpo": {"pontos": [1, 2]}, "tempo": 10, "limite": 1024, "metodo": "PUT"},
            "credencial": {"url": self.servidor.base + "/colecoes/x/pontos", "cabecalhos": {}},
        })
        recebido = self.servidor.recebidos[0]
        self.assertEqual(recebido["metodo"], "PUT")
        self.assertEqual(json.loads(recebido["corpo"]), {"pontos": [1, 2]})

    def test_delete_sem_corpo_nao_manda_corpo(self):
        self.servidor.rotas["/colecoes/x"] = (200, {}, b'{}', 0)
        self.cheetah.fonte["baixar"]("ia", {
            "config": {"corpo": None, "tempo": 10, "limite": 1024, "metodo": "DELETE"},
            "credencial": {"url": self.servidor.base + "/colecoes/x", "cabecalhos": {}},
        })
        recebido = self.servidor.recebidos[0]
        self.assertEqual(recebido["metodo"], "DELETE")
        self.assertEqual(recebido["corpo"], b"")

    def test_erro_http_devolve_status_e_corpo(self):
        self.servidor.rotas["/v1/chat"] = (400, {}, b'{"error": "modelo"}', 0)
        _, cabecalho, corpo = self._ler(self._baixar())
        self.assertEqual(cabecalho["status"], 400)
        self.assertEqual(corpo, b'{"error": "modelo"}')

    def test_nao_segue_redirecionamento(self):
        self.servidor.rotas["/v1/chat"] = (302, {"Location": self.servidor.base + "/outro"}, b"", 0)
        self.servidor.rotas["/outro"] = (200, {}, b"{}", 0)
        _, cabecalho, _ = self._ler(self._baixar())
        self.assertEqual(cabecalho["status"], 302)
        self.assertEqual([r["caminho"] for r in self.servidor.recebidos], ["/v1/chat"])

    def test_sem_conexao_vira_falha_de_rede_sem_endereco(self):
        porta_fechada = "http://127.0.0.1:1/v1/chat?key=" + CHAVE_FALSA
        nome, cabecalho, corpo = self._ler(self._baixar(url=porta_fechada))
        self.assertEqual(cabecalho, {"falha": "rede"})
        self.assertEqual(corpo, b"")
        self.assertNotIn(CHAVE_FALSA, nome)

    def test_demora_vira_falha_de_tempo(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b"{}", 3)
        _, cabecalho, _ = self._ler(self._baixar(tempo=1))
        self.assertEqual(cabecalho, {"falha": "tempo"})

    def test_resposta_maior_que_o_limite(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b"x" * 5000, 0)
        _, cabecalho, corpo = self._ler(self._baixar(limite=1000))
        self.assertEqual(cabecalho, {"falha": "grande"})
        self.assertEqual(corpo, b"")


# ------------------------------------------------------------ transporte

class TransporteTests(_ComServidor):
    def test_pedido_vai_para_a_maquina_e_a_resposta_volta(self):
        self.servidor.rotas["/v1/chat"] = (200, {"Content-Type": "application/json"}, b'{"texto": "ok"}', 0)
        resposta = self._post(
            self._transporte(), headers={"x-api-key": CHAVE_FALSA}, json={"pergunta": "férias"},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"texto": "ok"})
        pedido = self.cheetah.pedidos[0]
        self.assertEqual(pedido["operacao"], "baixar")
        self.assertEqual(pedido["config"]["corpo"], {"pergunta": "férias"})
        self.assertEqual(pedido["credencial"]["url"], self.servidor.base + "/v1/chat")
        cabecalhos = {k.lower() for k in pedido["credencial"]["cabecalhos"]}
        self.assertIn("x-api-key", cabecalhos)
        self.assertFalse(cabecalhos & {"host", "content-length", "accept-encoding", "connection"})
        self.assertNotIn(CHAVE_FALSA, json.dumps(pedido["config"]))

    def test_erro_do_provedor_chega_com_status_e_corpo(self):
        self.servidor.rotas["/v1/chat"] = (401, {}, b'{"error": "chave"}', 0)
        resposta = self._post(self._transporte(), json={})
        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta.content, b'{"error": "chave"}')

    def test_tempo_da_chamada_vem_da_configuracao(self):
        # Sem teto escondido: 400 s na tela valem 400 s na máquina.
        self.servidor.rotas["/v1/chat"] = (200, {}, b"{}", 0)
        self._post(self._transporte(prazo=600), timeout=400, json={})
        self.assertEqual(self.cheetah.timeouts[-1], 400)
        self.assertLess(self.cheetah.pedidos[-1]["config"]["tempo"], 400)
        self._post(self._transporte(prazo=40), timeout=400, json={})
        self.assertEqual(self.cheetah.timeouts[-1], 40)
        self._post(self._transporte(prazo=600), timeout=30, json={})
        self.assertEqual(self.cheetah.timeouts[-1], 30)

    def test_prazo_acabado_nao_chama_a_maquina(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(prazo=0.5), json={})
        self.assertEqual(erro.exception.code, "tempo_ia")
        self.assertEqual(self.cheetah.pedidos, [])

    def test_falha_de_rede_na_maquina_tenta_de_novo_e_avisa(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            transporte = self._transporte()
            # Tempo folgado: no Windows a recusa da porta leva ~2 s.
            with httpx2.Client(transport=transporte, timeout=60.0) as cliente:
                cliente.post("http://127.0.0.1:1/v1/chat?key=" + CHAVE_FALSA, json={})
        self.assertEqual(erro.exception.code, "sem_conexao_maquina")
        self.assertEqual(len(self.cheetah.pedidos), 2)
        self.assertNotIn(CHAVE_FALSA, str(erro.exception) + repr(erro.exception))

    def test_certificado_recusado_na_maquina(self):
        def executor(sha256, pedido, timeout, limite_saida):
            conteudo = b'{"falha": "tls"}\n'
            return json.dumps({"ok": True, "nome": "ia.bin", "tamanho": len(conteudo)}).encode() + b"\n" + conteudo

        executor.todos_cheios = lambda: False
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(executor=executor), json={})
        self.assertEqual(erro.exception.code, "certificado_maquina")

    def test_demora_do_provedor_vira_tempo_ia(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b"{}", 3)
        with mock.patch.object(ai_remote, "FOLGA_DA_FONTE_SEGUNDOS", 0), \
                self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(prazo=1.5), json={})
        self.assertEqual(erro.exception.code, "tempo_ia")

    def test_cheetah_cortou_por_tempo_vira_tempo_ia(self):
        self.cheetah.falhas = [SourceError("tempo_esgotado")]
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(), json={})
        self.assertEqual(erro.exception.code, "tempo_ia")

    def test_resposta_grande_demais(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b"x" * 5000, 0)
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(limite=1000), json={})
        self.assertEqual(erro.exception.code, "resposta_grande")

    def test_pedido_grande_demais_nao_vai_para_a_maquina(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(), json={"texto": "x" * (ai_remote.MAX_PEDIDO_BYTES + 10)})
        self.assertEqual(erro.exception.code, "pedido_grande_ia")
        self.assertEqual(self.cheetah.pedidos, [])

    def test_codigos_do_device_viram_mensagens_da_ia(self):
        casos = {
            "sem_maquina_ia": "sem_maquina_ia",
            "senha_incorreta": "maquina_ia_conta",
            "device_indisponivel": "maquina_ia_falhou",
            "pedido_grande": "pedido_grande_ia",
        }
        for codigo, esperado in casos.items():
            with self.subTest(codigo=codigo):
                self.cheetah.falhas = [SourceError(codigo)]
                with self.assertRaises(ai_provider.ProviderError) as erro:
                    self._post(self._transporte(), json={})
                self.assertEqual(erro.exception.code, esperado)
                self.assertNotIn(
                    service.mensagem_do_provedor(erro.exception), {"Falha no provedor de IA."},
                )

    def test_maquinas_cheias_esperam_na_fila_ate_liberar(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b'{"ok": 1}', 0)
        self.cheetah.falhas = [SourceError("device_ocupado"), SourceError("device_ocupado"), None]
        resposta = self._post(self._transporte(), json={})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(self.cheetah.pedidos), 3)
        self.assertEqual(len(self.relogio.dormidas), 2)

    def test_cheias_pela_conta_do_lion_nem_chamam(self):
        self.servidor.rotas["/v1/chat"] = (200, {}, b"{}", 0)
        cheias = [True, True, False]
        self.cheetah.todos_cheios = lambda: cheias.pop(0)
        self._post(self._transporte(), json={})
        self.assertEqual(len(self.cheetah.pedidos), 1)
        self.assertEqual(len(self.relogio.dormidas), 2)

    def test_fila_respeita_o_prazo(self):
        self.cheetah.todos_cheios = lambda: True
        with self.assertRaises(ai_provider.ProviderError) as erro:
            self._post(self._transporte(prazo=20), json={})
        self.assertEqual(erro.exception.code, "maquinas_ia_ocupadas")
        self.assertEqual(self.cheetah.pedidos, [])
        self.assertLessEqual(sum(self.relogio.dormidas), 20)

    def test_responder_completo_pelo_molde_passa_pela_maquina(self):
        molde = provider_template.molde_pronto("openai")
        corpo = {
            "model": "modelo-falso",
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "São 30 dias."}}],
        }
        self.servidor.rotas["/v1/chat/completions"] = (200, {}, json.dumps(corpo).encode(), 0)
        resposta = ai_provider.responder(
            template=molde, api_key=CHAVE_FALSA, model="modelo-falso", base_url=self.servidor.base + "/v1",
            instructions="Responda curto.", history=[], question="Quantos dias?", tools=[],
            executar=lambda *_: None, transport=self._transporte(),
        )
        self.assertEqual(resposta.text, "São 30 dias.")
        self.assertEqual(len(self.cheetah.pedidos), 1)


class ExecutorTodosCheiosTests(unittest.TestCase):
    def setUp(self):
        source_remote.limpar_estado()
        self.addCleanup(source_remote.limpar_estado)

    def _device(self, nome, limite):
        return source_remote.DeviceIa(
            agent_id=f"agent-{nome}", name=nome, host=nome, port=8443, tls_cert_sha256="ab" * 32,
            token_encrypted="t", credential_id=1, modo="sem_tela", max_concurrent=limite,
        )

    def test_so_cheio_quando_todos_estao_no_limite(self):
        executor = source_remote.ExecutorRemoto(db=None, devices=[self._device("a", 1), self._device("b", 2)])
        self.assertFalse(executor.todos_cheios())
        source_remote._ocupar("agent-a")
        source_remote._ocupar("agent-b")
        self.assertFalse(executor.todos_cheios())
        source_remote._ocupar("agent-b")
        self.assertTrue(executor.todos_cheios())

    def test_sem_device_nao_e_cheio(self):
        self.assertFalse(source_remote.ExecutorRemoto(db=None, devices=[]).todos_cheios())


# ------------------------------------------------------------ serviço

class ServicoUsaAMaquinaTests(base_assistentes.AssistantsServiceTests):
    def test_pergunta_comum_usa_o_transporte_da_maquina(self):
        self._perguntar(self.ana)
        self.assertIsInstance(self.respostas[-1]["transport"], ai_remote.TransporteNaMaquina)

    def test_testar_provedor_classico_usa_a_maquina(self):
        chamadas = []
        with mock.patch.object(service.ai_provider, "testar_conexao", lambda *a, **k: chamadas.append(k)):
            service.testar_provedor(self.db, self.admin, self.provedor.id)
        self.assertIsInstance(chamadas[0].get("transport"), ai_remote.TransporteNaMaquina)

    def test_molde_de_sessao_continua_saindo_do_lion(self):
        provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Agents",
            template=service.provider_template.molde_pronto("openai_agents"), model="modelo-falso",
            base_url="https://ia.exemplo/v1", api_key=CHAVE_FALSA,
        )
        chamadas = []
        with mock.patch.object(service.provider_session, "testar_conexao", lambda *a, **k: chamadas.append(k)):
            service.testar_provedor(self.db, self.admin, provedor.id)
        self.assertEqual(len(chamadas), 1)
        self.assertNotIn("transport", chamadas[0])

    def test_mensagens_novas_sao_claras(self):
        for codigo in (
            "sem_maquina_ia", "maquinas_ia_ocupadas", "maquina_ia_conta", "maquina_ia_falhou",
            "sem_conexao_maquina", "certificado_maquina", "tempo_ia", "resposta_grande", "pedido_grande_ia",
        ):
            with self.subTest(codigo=codigo):
                self.assertIn(codigo, service.PROVIDER_ERROR_MESSAGES)


# Usa só o preparo (setUp) dos testes dos Assistentes: os testes de lá
# já rodam no arquivo deles.
for _nome in dir(base_assistentes.AssistantsServiceTests):
    if _nome.startswith("test_") and _nome not in ServicoUsaAMaquinaTests.__dict__:
        setattr(ServicoUsaAMaquinaTests, _nome, None)


if __name__ == "__main__":
    unittest.main()
