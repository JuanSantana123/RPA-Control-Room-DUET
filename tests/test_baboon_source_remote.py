"""Execução das Fontes dos Assistentes na máquina de IA (Etapa 3a).

Um Cheetah falso responde como as rotas /sources/packages do
RPA-Agent. Cobre: envio do pacote só quando falta, consulta sem
senha, instalação com a conta, execução com a conta, Device fixo
durante a pergunta, troca de Device em falha da máquina, parada em
falha da Fonte ou da conta, conta recusada não repetida em outro
Device, erro do Cheetah nunca repassado e escolha dos Devices.

Nada aqui abre conexão de rede.
"""

import hashlib
import json
import os
import tempfile
import threading
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

import requests
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from baboon import source_remote, sources
from core.timezone import local_now_naive
from models import Agent, Base
from vault.device_credentials_runtime import (
    DeviceExecutionCredentialError,
    DeviceWindowsExecutionCredential,
)


@compiles(JSONB, "sqlite")
def _jsonb_no_sqlite(_type, _compiler, **_kw):
    return "JSON"


SENHA = "senha-de-teste-nao-real"
SAIDA_OK = json.dumps({"ok": True, "resultados": [], "texto": "resposta"}).encode("utf-8") + b"\n"


class _Resposta:
    def __init__(self, status: int, corpo):
        self.status_code = status
        if isinstance(corpo, bytes):
            self.content = corpo
            self._json = None
        else:
            self._json = corpo
            self.content = json.dumps(corpo).encode("utf-8")

    def json(self):
        if self._json is None:
            raise ValueError("sem json")
        return self._json


def _erro(status: int, codigo: str, mensagem: str = "texto do Cheetah") -> _Resposta:
    return _Resposta(status, {"detail": {"code": codigo, "message": mensagem}})


class _CheetahFalso:
    """Guarda o estado de cada Device e grava as chamadas recebidas."""

    def __init__(self):
        self.chamadas: list[dict] = []
        self.pacotes: dict[str, set[str]] = {}
        self.ambientes: dict[str, set[str]] = {}
        self.requirements = True
        # host -> lista de respostas forçadas para /run (consumidas em ordem)
        self.run_forcado: dict[str, list] = {}
        self.prepare_forcado: dict[str, list] = {}

    def _host(self, url: str) -> str:
        return url.split("//", 1)[1].split(":", 1)[0]

    def post(self, url, *, fingerprint, headers, timeout, json=None):
        host = self._host(url)
        sha = url.split("/sources/packages/", 1)[1].split("/", 1)[0]
        operacao = url.rsplit("/", 1)[1]
        self.chamadas.append({
            "host": host, "op": operacao, "corpo": json, "timeout": timeout,
            "fingerprint": fingerprint, "headers": headers,
        })
        forcados = (self.run_forcado if operacao == "run" else self.prepare_forcado).get(host)
        if forcados:
            resposta = forcados.pop(0)
            if isinstance(resposta, Exception):
                raise resposta
            return resposta
        if sha not in self.pacotes.get(host, set()):
            return _erro(404, "pacote_ausente")
        pronto = (not self.requirements) or sha in self.ambientes.get(host, set())
        if operacao == "prepare":
            if not pronto and (json.get("conta") or json.get("instalar")):
                self.ambientes.setdefault(host, set()).add(sha)
                pronto = True
            return _Resposta(200, {
                "status": "success", "sha256": sha, "requirements": self.requirements,
                "ambiente": "pronto" if pronto else "pendente",
            })
        if not pronto:
            return _erro(409, "ambiente_pendente")
        return _Resposta(200, SAIDA_OK)

    def put(self, url, *, fingerprint, headers, timeout, data=None):
        host = self._host(url)
        sha = url.split("/sources/packages/", 1)[1]
        self.chamadas.append({"host": host, "op": "put", "corpo": None, "timeout": timeout, "bytes": len(data)})
        assert hashlib.sha256(data).hexdigest() == sha
        self.pacotes.setdefault(host, set()).add(sha)
        return _Resposta(200, {"status": "success", "sha256": sha})

    def ops(self, host: str | None = None) -> list[str]:
        return [c["op"] for c in self.chamadas if host is None or c["host"] == host]


def _device(nome: str, credential_id: int | None = 1) -> source_remote.DeviceIa:
    return source_remote.DeviceIa(
        agent_id=f"agent-{nome}",
        name=nome,
        host=nome,
        port=8443,
        tls_cert_sha256="ab" * 32,
        token_encrypted=f"token-{nome}",
        credential_id=credential_id,
        modo="sem_tela",
    )


class _Base(unittest.TestCase):
    def setUp(self):
        source_remote.limpar_estado()
        self.tmp = tempfile.TemporaryDirectory()
        self.conteudo = b"PK-zip-de-teste"
        self.sha = hashlib.sha256(self.conteudo).hexdigest()
        caminho = Path(self.tmp.name) / f"{self.sha}.zip"
        caminho.write_bytes(self.conteudo)
        self.cheetah = _CheetahFalso()

        def credencial(*, credential_id, db):
            if credential_id == 99:
                raise DeviceExecutionCredentialError("sem credencial")
            return DeviceWindowsExecutionCredential(
                credential_id=credential_id, name="conta", domain="EMPRESA",
                username=f"svc{credential_id}", password=SENHA,
            )

        self.patches = [
            mock.patch.object(source_remote, "agent_post", self.cheetah.post),
            mock.patch.object(source_remote, "agent_put", self.cheetah.put),
            mock.patch.object(source_remote, "descriptografar_agent_token", lambda t: f"claro-{t}"),
            mock.patch.object(source_remote, "resolver_credencial_windows_device", credencial),
            mock.patch.object(source_remote, "caminho_pacote", lambda sha: Path(self.tmp.name) / f"{sha}.zip"),
            mock.patch.object(source_remote, "log_event", autospec=True),
        ]
        for patch in self.patches:
            patch.start()
        self.log_event = source_remote.log_event

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.tmp.cleanup()
        source_remote.limpar_estado()

    def _executor(self, *devices):
        return source_remote.ExecutorRemoto(db=None, devices=list(devices))

    def _pedido(self):
        return {"operacao": "ferramenta", "funcao": "buscar", "permitidas": ["buscar"],
                "pergunta": "férias", "config": {}, "credencial": None, "pasta_fonte": "C:/lion"}


class FluxoTests(_Base):
    def test_envia_pacote_consulta_sem_senha_instala_com_conta_e_executa(self):
        executor = self._executor(_device("a"))
        saida = executor(self.sha, self._pedido(), 20, 1024)

        self.assertEqual(saida, SAIDA_OK)
        self.assertEqual(self.cheetah.ops(), ["prepare", "put", "prepare", "prepare", "run"])
        consulta1, _, consulta2, instalar, run = self.cheetah.chamadas
        self.assertNotIn("conta", consulta1["corpo"])
        self.assertNotIn("conta", consulta2["corpo"])
        self.assertEqual(instalar["corpo"]["conta"]["senha"], SENHA)
        self.assertEqual(run["corpo"]["conta"]["usuario"], "svc1")
        self.assertEqual(run["corpo"]["modo"], "sem_tela")
        self.assertEqual(run["corpo"]["timeout_segundos"], 20)
        # O Cheetah define a pasta da Fonte: o Lion não envia a dele.
        self.assertNotIn("pasta_fonte", run["corpo"]["pedido"])
        self.assertEqual(run["headers"]["Authorization"], "Bearer claro-token-a")
        self.assertEqual(run["fingerprint"], "ab" * 32)
        # Tempo da chamada maior que o tempo da Fonte.
        self.assertGreater(run["timeout"][1], 20)
        self.assertEqual(executor.device_usado, "agent-a")

    def test_segunda_chamada_fica_no_mesmo_device_sem_preparar_de_novo(self):
        executor = self._executor(_device("a"), _device("b"))
        executor(self.sha, self._pedido(), 20, 1024)
        antes = len(self.cheetah.chamadas)
        executor(self.sha, self._pedido(), 20, 1024)
        novas = self.cheetah.chamadas[antes:]
        self.assertEqual([(c["host"], c["op"]) for c in novas], [("a", "run")])

    def test_sem_requirements_nao_manda_conta_para_preparar(self):
        self.cheetah.requirements = False
        self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        preparos = [c for c in self.cheetah.chamadas if c["op"] == "prepare"]
        self.assertTrue(preparos)
        self.assertTrue(all("conta" not in c["corpo"] for c in preparos))

    def test_device_perdeu_ambiente_prepara_de_novo_uma_vez(self):
        executor = self._executor(_device("a"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.cheetah.run_forcado["a"] = [_erro(409, "ambiente_pendente")]
        self.cheetah.ambientes["a"].clear()
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024), SAIDA_OK)

    def test_integra_com_executar_ferramenta(self):
        saida = sources.executar_ferramenta(
            self.sha, "buscar", ["buscar"], "férias", {}, None, executor=self._executor(_device("a"))
        )
        self.assertEqual(saida.texto, "resposta")


class TrocaDeDeviceTests(_Base):
    def test_device_ocupado_passa_para_o_proximo(self):
        self.cheetah.pacotes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.ambientes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.run_forcado["a"] = [_erro(503, "device_ocupado")]
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024), SAIDA_OK)
        self.assertEqual(executor.device_usado, "agent-b")
        self.log_event.assert_called_once()
        self.assertEqual(self.log_event.call_args.kwargs["event"], "source.device_failed")
        self.assertNotIn("férias", str(self.log_event.call_args))

    def test_certificado_diferente_passa_para_o_proximo(self):
        from core.tls_pinning import TlsPinningError

        self.cheetah.prepare_forcado["a"] = [requests.exceptions.SSLError("fingerprint mismatch")]
        self.cheetah.prepare_forcado["b"] = [TlsPinningError("https")]
        executor = self._executor(_device("a"), _device("b"), _device("c"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(executor.device_usado, "agent-c")

    def test_codigo_novo_do_cheetah_para_com_o_codigo(self):
        self.cheetah.prepare_forcado["a"] = [_erro(500, "codigo_novo")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"), _device("b"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "codigo_novo")

    def test_sem_conexao_passa_para_o_proximo(self):
        self.cheetah.prepare_forcado["a"] = [requests.exceptions.ConnectionError("recusada")]
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024), SAIDA_OK)
        self.assertEqual(executor.device_usado, "agent-b")

    def test_token_recusado_passa_para_o_proximo(self):
        self.cheetah.prepare_forcado["a"] = [_Resposta(401, {"detail": "Unauthorized"})]
        executor = self._executor(_device("a"), _device("b"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(executor.device_usado, "agent-b")

    def test_device_sem_conta_passa_para_o_proximo(self):
        executor = self._executor(_device("a", credential_id=None), _device("b"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(executor.device_usado, "agent-b")

    def test_erro_da_fonte_para_sem_tentar_outro_device(self):
        self.cheetah.pacotes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.ambientes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.run_forcado["a"] = [_erro(502, "erro_na_fonte")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"), _device("b"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "erro_na_fonte")
        self.assertEqual(self.cheetah.ops("b"), [])

    def test_tempo_esgotado_na_leitura_nao_repete_em_outro_device(self):
        self.cheetah.pacotes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.ambientes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.run_forcado["a"] = [requests.exceptions.ReadTimeout("lento")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"), _device("b"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "tempo_esgotado")
        self.assertEqual(self.cheetah.ops("b"), [])

    def test_senha_recusada_nao_repete_a_mesma_conta_em_outro_device(self):
        for host in "abc":
            self.cheetah.pacotes[host] = {self.sha}
            self.cheetah.ambientes[host] = {self.sha}
        self.cheetah.run_forcado["a"] = [_erro(401, "senha_incorreta")]
        executor = self._executor(_device("a", 1), _device("b", 1), _device("c", 2))
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(self.cheetah.ops("b"), [])
        self.assertEqual(executor.device_usado, "agent-c")

    def test_senha_recusada_sem_outra_conta_devolve_o_codigo(self):
        self.cheetah.pacotes = {"a": {self.sha}}
        self.cheetah.ambientes = {"a": {self.sha}}
        self.cheetah.run_forcado["a"] = [_erro(401, "senha_incorreta")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "senha_incorreta")

    def test_tenta_no_maximo_tres_devices(self):
        devices = [_device(h) for h in "abcde"]
        for h in "abcde":
            self.cheetah.prepare_forcado[h] = [_erro(503, "device_ocupado")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(*devices)(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "device_ocupado")
        self.assertEqual(len({c["host"] for c in self.cheetah.chamadas}), 3)

    def test_sem_device_de_ia(self):
        with self.assertRaises(sources.SourceError) as erro:
            self._executor()(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "sem_maquina_ia")

    def test_device_fixo_falhou_volta_a_escolher(self):
        executor = self._executor(_device("a"), _device("b"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.cheetah.run_forcado["a"] = [_erro(503, "device_ocupado")]
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(executor.device_usado, "agent-b")


def _caiu_depois_do_envio():
    import urllib3

    return requests.exceptions.ConnectionError(
        urllib3.exceptions.ProtocolError("Connection aborted.", ConnectionResetError("reset"))
    )


def _recusou_conexao():
    import urllib3

    motivo = urllib3.exceptions.NewConnectionError(None, "Failed to establish a new connection: recusada")
    return requests.exceptions.ConnectionError(urllib3.exceptions.MaxRetryError(None, "/run", motivo))


class AcaoIncertaTests(_Base):
    """Função que age não pode rodar duas vezes por causa de uma queda de rede."""

    def setUp(self):
        super().setUp()
        self.cheetah.pacotes = {"a": {self.sha}, "b": {self.sha}}
        self.cheetah.ambientes = {"a": {self.sha}, "b": {self.sha}}

    def test_funcao_que_age_e_conexao_cai_depois_do_envio_nao_repete(self):
        self.cheetah.run_forcado["a"] = [_caiu_depois_do_envio()]
        executor = self._executor(_device("a"), _device("b"))
        with self.assertRaises(sources.SourceError) as erro:
            executor(self.sha, self._pedido(), 20, 1024, age=True)
        self.assertEqual(erro.exception.code, "acao_incerta")
        self.assertEqual(self.cheetah.ops("b"), [])

    def test_funcao_que_age_e_conexao_recusada_tenta_outra_maquina(self):
        self.cheetah.run_forcado["a"] = [_recusou_conexao()]
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024, age=True), SAIDA_OK)
        self.assertEqual(executor.device_usado, "agent-b")

    def test_funcao_que_age_e_tempo_de_conexao_tenta_outra_maquina(self):
        self.cheetah.run_forcado["a"] = [requests.exceptions.ConnectTimeout("sem resposta ao conectar")]
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024, age=True), SAIDA_OK)

    def test_funcao_que_so_le_continua_tentando_outra_maquina(self):
        self.cheetah.run_forcado["a"] = [_caiu_depois_do_envio()]
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024), SAIDA_OK)
        self.assertEqual(executor.device_usado, "agent-b")

    def test_preparar_que_cai_antes_do_run_tenta_outra_maquina(self):
        self.cheetah.prepare_forcado["a"] = [_caiu_depois_do_envio()]
        self.cheetah.ambientes = {"b": {self.sha}}
        executor = self._executor(_device("a"), _device("b"))
        self.assertEqual(executor(self.sha, self._pedido(), 20, 1024, age=True), SAIDA_OK)

    def test_executar_ferramenta_avisa_que_a_funcao_age(self):
        self.cheetah.run_forcado["a"] = [_caiu_depois_do_envio()]
        with self.assertRaises(sources.SourceError) as erro:
            sources.executar_ferramenta(
                self.sha, "buscar", ["buscar"], "abrir chamado", {}, None,
                executor=self._executor(_device("a"), _device("b")), age=True,
            )
        self.assertEqual(erro.exception.code, "acao_incerta")

    def test_executor_local_sem_age_continua_funcionando(self):
        chamadas = []

        def local(sha, pedido, timeout, limite):
            chamadas.append(pedido["funcao"])
            return SAIDA_OK

        sources.executar_ferramenta(self.sha, "buscar", ["buscar"], "x", {}, None, executor=local)
        self.assertEqual(chamadas, ["buscar"])


class MaquinasNaAuditoriaTests(_Base):
    """A Auditoria diz qual máquina atendeu e quais falharam antes."""

    def test_registra_a_maquina_que_atendeu(self):
        executor = self._executor(_device("a"))
        executor(self.sha, self._pedido(), 20, 1024)
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(source_remote.tirar_maquinas_usadas(), "fonte=a (agent-a)")

    def test_registra_as_que_falharam_antes(self):
        self.cheetah.prepare_forcado["a"] = [requests.exceptions.ConnectionError("recusada")]
        executor = self._executor(_device("a"), _device("b"))
        executor(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(
            source_remote.tirar_maquinas_usadas(), "fonte=b (agent-b); falharam=a (agent-a)"
        )

    def test_papel_ia_separa_da_fonte(self):
        ia = source_remote.ExecutorRemoto(db=None, devices=[_device("a")], papel="ia")
        fonte = self._executor(_device("b"))
        ia(self.sha, self._pedido(), 20, 1024)
        fonte(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(source_remote.tirar_maquinas_usadas(), "ia=a (agent-a); fonte=b (agent-b)")

    def test_tirar_limpa_a_lista(self):
        self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        source_remote.tirar_maquinas_usadas()
        self.assertEqual(source_remote.tirar_maquinas_usadas(), "")

    def test_nome_nao_quebra_o_registro(self):
        device = source_remote.DeviceIa(
            agent_id="agent-x", name="IA; 01\nfalso=1", host="x", port=8443, tls_cert_sha256="ab" * 32,
            token_encrypted="token-x", credential_id=1, modo="sem_tela",
        )
        self._executor(device)(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(source_remote.tirar_maquinas_usadas(), "fonte=IA, 01 falso=1 (agent-x)")


    def test_muitas_maquinas_nao_tomam_o_detalhe_todo(self):
        for indice in range(8):
            source_remote._anotar_maquina("fonte", _device(f"m{indice}" + "x" * 70), False)
        texto = source_remote.tirar_maquinas_usadas()
        self.assertTrue(texto.startswith("falharam="), texto)
        self.assertLessEqual(len(texto), source_remote.MAX_TEXTO_DAS_MAQUINAS)


class SegurancaTests(_Base):
    def test_mensagem_e_corpo_do_cheetah_nunca_sao_repassados(self):
        self.cheetah.prepare_forcado["a"] = [
            _erro(500, "erro_na_fonte", 'Traceback (most recent call last): File "C:\\segredo.py"')
        ]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "erro_na_fonte")
        self.assertIsNone(erro.exception.detail)
        self.assertNotIn("Traceback", str(erro.exception))

    def test_codigo_fora_do_formato_vira_device_indisponivel(self):
        self.cheetah.prepare_forcado["a"] = [_erro(500, "Traceback <html>")]
        self.cheetah.prepare_forcado["b"] = [_Resposta(502, b"<html>proxy</html>")]
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"), _device("b"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "device_indisponivel")

    def test_senha_so_vai_na_instalacao_e_na_execucao(self):
        self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        com_senha = [c["op"] for c in self.cheetah.chamadas if SENHA in json.dumps(c["corpo"] or {})]
        self.assertEqual(com_senha, ["prepare", "run"])

    def test_pacote_alterado_no_lion_nao_e_enviado(self):
        (Path(self.tmp.name) / f"{self.sha}.zip").write_bytes(b"outro conteudo")
        with self.assertRaises(sources.SourceError) as erro:
            self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(erro.exception.code, "pacote_alterado")
        self.assertNotIn("put", self.cheetah.ops())

    def test_mensagens_do_lion_para_todos_os_codigos(self):
        from baboon.assistants_service import SOURCE_ERROR_MESSAGES

        codigos = source_remote.CODIGOS_DE_MAQUINA | source_remote.CODIGOS_DA_CONTA | {
            "sem_maquina_ia", "erro_na_fonte", "saida_grande", "instalacao_falhou",
            "ambiente_pendente", "requirements_invalido", "pacote_inseguro", "pedido_grande",
        }
        faltando = sorted(c for c in codigos if c not in SOURCE_ERROR_MESSAGES)
        self.assertEqual(faltando, [])


class OcupacaoTests(_Base):
    def test_conta_durante_a_chamada_e_libera_depois(self):
        vistos = []
        original = self.cheetah.post

        def post(url, **kwargs):
            vistos.append(source_remote.ocupacao("agent-a"))
            return original(url, **kwargs)

        with mock.patch.object(source_remote, "agent_post", post):
            self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        self.assertTrue(vistos and all(v == 1 for v in vistos))
        self.assertEqual(source_remote.ocupacao("agent-a"), 0)

    def test_escolhe_o_menos_ocupado(self):
        for host in "ab":
            self.cheetah.pacotes[host] = {self.sha}
            self.cheetah.ambientes[host] = {self.sha}
        source_remote._ocupar("agent-a")
        try:
            executor = self._executor(_device("a"), _device("b"))
            executor(self.sha, self._pedido(), 20, 1024)
        finally:
            source_remote._liberar("agent-a")
        self.assertEqual(executor.device_usado, "agent-b")

    def test_libera_mesmo_quando_falha(self):
        self.cheetah.prepare_forcado["a"] = [_erro(502, "erro_na_fonte")]
        with self.assertRaises(sources.SourceError):
            self._executor(_device("a"))(self.sha, self._pedido(), 20, 1024)
        self.assertEqual(source_remote.ocupacao("agent-a"), 0)

    def test_contagem_segura_entre_threads(self):
        def trabalho():
            for _ in range(200):
                source_remote._ocupar("agent-x")
                source_remote._liberar("agent-x")

        threads = [threading.Thread(target=trabalho) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(source_remote.ocupacao("agent-x"), 0)


class EscolhaDosDevicesTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        # btrim existe no PostgreSQL (CHECK de manutenção); no SQLite não.
        event.listen(
            self.engine, "connect",
            lambda conexao, _: conexao.create_function("btrim", 1, lambda v: v.strip() if v else v),
        )
        Base.metadata.create_all(self.engine, tables=[Agent.__table__])
        self.db = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _agent(self, agent_id, **campos):
        dados = dict(
            agent_id=agent_id, agent_token_hash=f"h-{agent_id}", agent_token_encrypted="cifrado",
            name=agent_id, host="10.0.0.1", port=8443, tls_cert_sha256="ab" * 32,
            rpa_directory="C:/rpa", status="online", accepting_work=True, workload_role="ai",
            last_heartbeat=local_now_naive(), session_status="unknown", execution_credential_id=1,
            display_supported=[], is_active=1,
        )
        dados.update(campos)
        self.db.add(Agent(**dados))

    def test_so_devices_de_ia_disponiveis_e_saudaveis(self):
        self._agent("ia")
        self._agent("rpa-e-ia", workload_role="rpa_ai")
        self._agent("so-rpa", workload_role="rpa")
        self._agent("manutencao", accepting_work=False, maintenance_reason="troca de disco")
        self._agent("excluido", is_active=0)
        self._agent("offline", status="offline")
        self._agent("atrasado", last_heartbeat=local_now_naive() - timedelta(hours=2))
        self._agent("sem-certificado", tls_cert_sha256=None)
        self._agent("sem-host", host="")
        self.db.commit()

        ids = [d.agent_id for d in source_remote.listar_devices_ia(self.db)]
        self.assertEqual(ids, ["ia", "rpa-e-ia"])

    def test_device_nao_carrega_token_aberto(self):
        self._agent("ia")
        self.db.commit()
        device = source_remote.listar_devices_ia(self.db)[0]
        self.assertEqual(device.token_encrypted, "cifrado")
        self.assertEqual(device.modo, "sem_tela")
        self.assertEqual(device.max_concurrent, 4)

    def test_device_le_modo_e_limite_configurados(self):
        self._agent("ia", ai_run_mode="sessao_aberta", ai_max_concurrent=12)
        self.db.commit()
        device = source_remote.listar_devices_ia(self.db)[0]
        self.assertEqual(device.modo, "sessao_aberta")
        self.assertEqual(device.max_concurrent, 12)

    def test_valores_fora_do_contrato_voltam_ao_padrao(self):
        agente = Agent(ai_run_mode="gpu", ai_max_concurrent=0)
        self.assertEqual(source_remote._modo_do_device(agente), "sem_tela")
        self.assertEqual(source_remote._limite_do_device(agente), 4)
        for invalido in (None, 33, True, "4"):
            agente.ai_max_concurrent = invalido
            self.assertEqual(source_remote._limite_do_device(agente), 4)


class OrdemPorLimiteTests(unittest.TestCase):
    def setUp(self):
        source_remote.limpar_estado()

    def tearDown(self):
        source_remote.limpar_estado()

    def test_ocupacao_conta_em_proporcao_ao_limite(self):
        grande = _device("grande")
        grande = source_remote.DeviceIa(**{**grande.__dict__, "max_concurrent": 16})
        pequeno = source_remote.DeviceIa(**{**_device("pequeno").__dict__, "max_concurrent": 2})
        # 3 de 16 é menos ocupado que 1 de 2.
        for _ in range(3):
            source_remote._ocupar(grande.agent_id)
        source_remote._ocupar(pequeno.agent_id)

        executor = source_remote.ExecutorRemoto(db=None, devices=[pequeno, grande])
        self.assertEqual([d.name for d in executor._candidatos()], ["grande", "pequeno"])

    def test_device_cheio_vai_para_o_fim(self):
        cheio = source_remote.DeviceIa(**{**_device("cheio").__dict__, "max_concurrent": 1})
        livre = source_remote.DeviceIa(**{**_device("livre").__dict__, "max_concurrent": 32})
        source_remote._ocupar(cheio.agent_id)
        for _ in range(31):
            source_remote._ocupar(livre.agent_id)

        executor = source_remote.ExecutorRemoto(db=None, devices=[cheio, livre])
        self.assertEqual([d.name for d in executor._candidatos()], ["livre", "cheio"])


if __name__ == "__main__":
    unittest.main()
