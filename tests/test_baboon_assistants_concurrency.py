"""Muitas perguntas ao mesmo tempo não travam o Control Room.

Duas garantias:

- enquanto a pergunta espera a IA ou o Cheetah, nenhuma conexão do banco
  fica presa. Todos os testes dos Assistentes rodam de novo aqui, agora
  conferindo o pool em cada espera;
- as rotas que esperam usam threads próprias, sem limite, e não as 40 das
  telas, dos robôs e dos Devices.

Nada aqui chama a rede, lê o ambiente real ou usa uma chave de verdade.
"""

import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import test_baboon_acting_assistants as agir
import test_baboon_assistants as base
import test_baboon_source_remote as remoto

from api import baboon_assistants as api
from baboon import assistants_service as service
from baboon import ai_access, source_remote
from core.request_context import get_request_id, request_id_context
from models import BaboonAssistant, BaboonAssistantAuditEvent, BaboonConversation


def _engine_em_arquivo(pasta: str):
    # Em arquivo o SQLite usa o mesmo tipo de pool do PostgreSQL, e dá
    # para contar as conexões presas.
    return create_engine(f"sqlite+pysqlite:///{Path(pasta, 'teste.db').as_posix()}")


class _VigiaDoPool:
    """Repete os testes da classe base conferindo o pool em cada espera."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        with mock.patch.object(base, "create_engine", lambda _url: _engine_em_arquivo(self.pasta.name)):
            super().setUp()
        self.presas = []
        self.vigias = []
        esperas = [
            (service.ai_provider, "responder"),
            (service.ai_provider, "testar_conexao"),
            (service.sources, "executar_ferramenta"),
            (service.sources, "responder"),
            (service.sources, "baixar"),
            (service.provider_session, "perguntar"),
            (service.provider_session, "decidir"),
            (service.provider_session, "cancelar"),
            (service.provider_session, "encerrar"),
            (service.provider_session, "testar_conexao"),
        ]
        for modulo, nome in esperas:
            vigia = mock.patch.object(modulo, nome, self._vigiar(nome, getattr(modulo, nome)))
            vigia.start()
            self.vigias.append(vigia)

    def _vigiar(self, nome, original):
        def funcao(*args, **kwargs):
            self._conferir(nome)
            try:
                return original(*args, **kwargs)
            finally:
                # A função da Fonte roda no meio da espera: também devolve.
                self._conferir(f"fim de {nome}")

        return funcao

    def _conferir(self, onde):
        if self.engine.pool.checkedout():
            self.presas.append(onde)

    def tearDown(self):
        for vigia in reversed(self.vigias):
            vigia.stop()
        super().tearDown()
        self.assertEqual(self.presas, [], "conexão do banco presa durante a espera")


class PerguntasSoltamOBancoTests(_VigiaDoPool, base.AssistantsServiceTests):
    def test_conversa_apagada_durante_a_espera_vira_aviso(self):
        primeira = self._perguntar(self.ana)["conversation"]["id"]
        original = service.ai_provider.responder

        def apagar_no_meio(**kwargs):
            with sessionmaker(bind=self.engine)() as outra:
                outra.delete(outra.get(BaboonConversation, primeira))
                outra.commit()
            return original(**kwargs)

        with mock.patch.object(service.ai_provider, "responder", apagar_no_meio):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana, conversa=primeira)), 409)

    def test_assistente_excluido_durante_a_espera_vira_aviso(self):
        original = service.ai_provider.responder

        def excluir_no_meio(**kwargs):
            with sessionmaker(bind=self.engine)() as outra:
                outra.delete(outra.get(BaboonAssistant, self.assistente.id))
                outra.commit()
            return original(**kwargs)

        with mock.patch.object(service.ai_provider, "responder", excluir_no_meio):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 409)


class AcoesSoltamOBancoTests(_VigiaDoPool, agir.ActingAssistantsTests):
    def test_negacao_automatica_fica_na_auditoria_mesmo_se_o_provedor_cair(self):
        assistente = self._agente()
        config = service._config_publicada(self.db, assistente)
        config.can_act = False
        self.rodadas = [self._rodada(aprovacao=self._pedido()), service.provider_session.ProviderError("conexao")]
        with mock.patch.object(service, "_config_publicada", lambda *_: config):
            self.assertEqual(self._status(lambda: self._perguntar(assistente)), 502)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["denied_auto"])

    def test_conversa_apagada_durante_a_espera_fecha_a_sessao_do_provedor(self):
        for pedido, fechar in ((None, "encerrar"), (self._pedido(), "cancelar")):
            with self.subTest(fechar=fechar):
                assistente = self._agente(name=f"Agente {fechar}")
                self.rodadas = [self._rodada()]
                conversa = self._perguntar(assistente)["conversation"]["id"]

                def apagar_no_meio(**_kwargs):
                    with sessionmaker(bind=self.engine)() as outra:
                        outra.delete(outra.get(BaboonConversation, conversa))
                        outra.commit()
                    return self._rodada(aprovacao=pedido, sessao="sess_2")

                self.rodadas = [apagar_no_meio]
                self.assertEqual(self._status(lambda: self._perguntar(assistente, conversa=conversa)), 409)
                self.assertEqual(self._nomes()[-1], fechar)
                self.assertEqual(self._ultima(fechar)["estado"], {"guardados": {"sessao": "sess_2"}})


class ExecutorSoltaOBancoTests(remoto._Base):
    def test_le_device_e_conta_e_devolve_a_conexao_antes_de_chamar_o_cheetah(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        engine = _engine_em_arquivo(pasta.name)
        self.addCleanup(engine.dispose)
        db = sessionmaker(bind=engine)()
        self.addCleanup(db.close)
        presas = []
        resolver = source_remote.resolver_credencial_windows_device

        def ler(valor):
            db.execute(text("select 1"))
            return valor

        def vigiar(original):
            def chamada(*args, **kwargs):
                presas.append(engine.pool.checkedout())
                return original(*args, **kwargs)

            return chamada

        with (
            mock.patch.object(source_remote, "listar_devices_ia", lambda _db: ler([remoto._device("a")])),
            mock.patch.object(
                source_remote, "resolver_credencial_windows_device", lambda **kw: ler(resolver(**kw))
            ),
            mock.patch.object(source_remote, "agent_post", vigiar(self.cheetah.post)),
            mock.patch.object(source_remote, "agent_put", vigiar(self.cheetah.put)),
        ):
            source_remote.ExecutorRemoto(db)(self.sha, self._pedido(), 20, 1000)
        self.assertIn("run", self.cheetah.ops())
        self.assertEqual(set(presas), {0})


# Mais do que as 40 threads que o FastAPI dá às rotas comuns.
JUNTAS = 60


class RotasDoChatTests(unittest.TestCase):
    """As rotas que esperam não disputam threads com o resto."""

    def setUp(self):
        app = FastAPI()

        @app.middleware("http")
        async def contexto(request, call_next):
            token = request_id_context.set(request.headers.get("X-Request-ID"))
            try:
                return await call_next(request)
            finally:
                request_id_context.reset(token)

        @app.get("/tela")
        def tela():
            return "ok"

        app.include_router(api.router)
        app.dependency_overrides[api.get_db] = lambda: None
        app.dependency_overrides[api.get_usuario_atual] = lambda: SimpleNamespace(id=1, username="ana")
        permissao = mock.patch("auth.permissions.usuario_tem_permissao", lambda *_a, **_k: True)
        permissao.start()
        self.addCleanup(permissao.stop)
        permissao_api = mock.patch.object(api, "usuario_tem_permissao", lambda *_a, **_k: True)
        permissao_api.start()
        self.addCleanup(permissao_api.stop)
        permissao_ia = mock.patch.object(ai_access, "usuario_tem_permissao", lambda *_a, **_k: True)
        permissao_ia.start()
        self.addCleanup(permissao_ia.stop)
        self.cliente = TestClient(app)
        self.cliente.__enter__()
        self.addCleanup(lambda: self.cliente.__exit__(None, None, None))

    def _todas_esperando(self, funcao, metodo, caminho, corpo=None):
        """JUNTAS chamadas esperam ao mesmo tempo e uma tela ainda responde."""

        trava = threading.Lock()
        soltar = threading.Event()
        todas = threading.Event()
        dentro = []

        def esperar(*_args, **_kwargs):
            with trava:
                dentro.append(get_request_id())
                if len(dentro) == JUNTAS:
                    todas.set()
            soltar.wait(20)
            raise service.AssistantServiceError(418, "fim do teste")

        def chamar(indice):
            return self.cliente.request(
                metodo, caminho, json=corpo, headers={"X-Request-ID": f"pedido-{indice:04d}"}
            )

        with mock.patch.object(service, funcao, esperar), ThreadPoolExecutor(JUNTAS + 1) as pessoas:
            pedidos = [pessoas.submit(chamar, i) for i in range(JUNTAS)]
            try:
                chegaram = todas.wait(8)
                tela = pessoas.submit(self.cliente.get, "/tela")
                try:
                    status_da_tela = tela.result(3).status_code
                except TimeoutError:
                    status_da_tela = "travou"
            finally:
                soltar.set()
            respostas = [p.result() for p in pedidos]
        self.assertTrue(chegaram, f"só {len(dentro)} de {JUNTAS} entraram juntas")
        self.assertEqual(status_da_tela, 200)
        self.assertEqual({r.status_code for r in respostas}, {418})
        self.assertEqual(respostas[0].json(), {"detail": "fim do teste"})
        # O número do pedido chega na thread do chat (auditoria).
        self.assertEqual(sorted(dentro), [f"pedido-{i:04d}" for i in range(JUNTAS)])

    def test_rotas_que_esperam_nao_travam_as_telas(self):
        pergunta = {"question": "oi", "conversation_id": None}
        casos = [
            ("enviar_pergunta", "POST", "/available/1/ask", pergunta),
            ("decidir_acao", "POST", "/conversations/1/decision", {"approve": True}),
            ("baixar_referencia", "GET", "/files/1", None),
            ("obter_conversa", "GET", "/conversations/1", None),
            ("excluir_conversa", "DELETE", "/conversations/1", None),
            ("enviar_pergunta", "POST", "/admin/assistants/1/draft/ask", pergunta),
            ("decidir_acao", "POST", "/admin/conversations/1/decision", {"approve": True}),
            ("testar_fonte", "POST", "/admin/sources/1/test", {"question": "oi"}),
            ("ver_erro_da_fonte", "GET", "/admin/run-steps/1/error", None),
            ("testar_provedor", "POST", "/admin/providers/1/test", None),
        ]
        for funcao, metodo, caminho, corpo in casos:
            with self.subTest(caminho=f"{metodo} {caminho}"):
                self._todas_esperando(funcao, metodo, f"/baboon/assistants{caminho}", corpo)


# As classes importadas não rodam de novo por este arquivo.
del _VigiaDoPool


if __name__ == "__main__":
    unittest.main()
