"""Preparar as máquinas de IA na publicação do agente.

- publicar com modo prepara antes: a versão antiga continua respondendo;
- "all" espera todas as máquinas, "any" entra com a primeira pronta;
- só máquina pronta atende; sem nenhuma pronta, vale a lista inteira;
- pôr ou tirar máquina não cria versão nova;
- conta recusada não é tentada em outra máquina (não bloqueia a conta).
"""

import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import test_baboon_assistants as base

from api import baboon_assistants as api
from baboon import assistants_service as service
from baboon import release_devices as preparo
from baboon import release_devices_worker as worker
from baboon import document_remote, document_wait, pdf_remote, source_remote
from models import (
    Agent,
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantFavorite,
    BaboonAssistantRelease,
    BaboonAssistantReleaseDevice,
)
from schemas.baboon_assistants import AssistantAdminItem, AssistantDevicesStatus


class ReleaseDevicesTests(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown_base = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _perguntar = base.AssistantsServiceTests._perguntar
    _status = base.AssistantsServiceTests._status

    def setUp(self):
        # O worker usa outras threads: todas na mesma conexão em memória.
        criar = base.create_engine
        with mock.patch.object(
            base, "create_engine",
            lambda url: criar(url, poolclass=StaticPool, connect_args={"check_same_thread": False}),
        ):
            self.setUp_base()
        # Só as rotas leem favoritos; a base de testes não cria a tabela.
        BaboonAssistantFavorite.__table__.create(self.engine)
        base.criar_maquina_ia(self.db, "ia-2")
        base.criar_maquina_ia(self.db, "ia-3")
        self.fabrica = sessionmaker(bind=self.engine)
        self.falhas = {}
        self.preparadas = []
        worker.limpar_estado()
        trocas = [
            mock.patch.object(source_remote, "preparar_maquina", self._preparar),
            mock.patch.object(preparo, "pacotes_da_versao", lambda _db, _copia: ([base.SHA], [])),
            # As credenciais do teste não existem: o FK do SQLite recusaria.
            mock.patch.object(source_remote, "listar_devices_ia", self._devices),
        ]
        for troca in trocas:
            troca.start()
            self.addCleanup(troca.stop)
        self.contas = {}
        self.fora = set()

    def tearDown(self):
        self.tearDown_base()

    def _devices(self, db):
        return [
            source_remote.DeviceIa(
                agent_id=a.agent_id, name=a.name, host="h", port=1, tls_cert_sha256="ab", token_encrypted="t",
                credential_id=self.contas.get(a.agent_id), modo=source_remote._modo_do_device(a),
            )
            for a in db.query(Agent).filter(Agent.is_active == 1).order_by(Agent.agent_id)
            if a.agent_id not in self.fora and a.workload_role != "rpa"
        ]

    def _preparar(self, _db, device, pacotes, opcionais=(), ao_avancar=None):
        self.preparadas.append(device.agent_id)
        codigo = self.falhas.get(device.agent_id)
        if codigo:
            raise source_remote.PreparoFalhou(codigo, device.credential_id)
        return True

    # ------------------------------------------------------------ auxiliares

    def _salvar(self, **campos):
        dados = {
            "name": "Assistente RH", "description": "Dúvidas de RH", "instructions": "Responda curto.",
            "provider_id": self.provedor.id, "role_ids": [self.rh.id], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        return service.salvar_assistente(self.db, self.admin, assistant_id=self.assistente.id, **dados)

    def _publicar(self, wait_for=None, **campos):
        if campos:
            self._salvar(**campos)
        return service.publicar_assistente(self.db, self.admin, self.assistente.id, True, wait_for=wait_for)

    def _rodada(self):
        self.db.commit()
        # Uma por vez: o SQLite em memória tem uma conexão só.
        worker.rodada(session_factory=self.fabrica, paralelas=1)
        self.db.expire_all()

    def _admin(self):
        self.db.refresh(self.assistente)
        return service.serializar_assistente_admin(self.db, self.assistente)

    def _estados(self):
        dados = service.maquinas_do_agente(self.db, self.admin, self.assistente.id)
        AssistantDevicesStatus(**dados)
        return {d["agent_id"]: d["status"] for d in dados["devices"]}

    def _atendem(self):
        self.db.refresh(self.assistente)
        return service._config_publicada(self.db, self.assistente).ai_devices

    def _erro(self, chamada):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            chamada()
        return contexto.exception

    def _eventos(self, nome):
        return self.db.query(BaboonAssistantAuditEvent).filter(BaboonAssistantAuditEvent.event == nome).all()

    TODAS = [base.MAQUINA, "ia-2", "ia-3"]

    # ------------------------------------------------------------ publicar

    def test_sem_modo_entra_na_hora(self):
        versao = self._admin()["published_version"]
        self._publicar(instructions="Nova.")
        dados = self._admin()
        self.assertEqual(dados["published_version"], versao + 1)
        self.assertIsNone(dados["pending_version"])

    def test_com_modo_a_versao_antiga_continua_no_ar(self):
        antes = self._admin()["published_version"]
        self._publicar("all", instructions="Nova.", ai_device_ids=self.TODAS)
        dados = self._admin()
        AssistantAdminItem(**dados, can_edit=True)
        self.assertEqual((dados["published_version"], dados["pending_version"]), (antes, antes + 1))
        self.assertEqual(dados["pending_mode"], "all")
        self.assertEqual(service._config_publicada(self.db, self.assistente).instructions, "Responda curto.")
        self.assertEqual(set(self._estados().values()), {"pendente"})

    def test_todas_so_troca_quando_todas_ficam_prontas(self):
        self.falhas["ia-3"] = "instalacao_falhou"
        self._publicar("all", instructions="Nova.", ai_device_ids=self.TODAS)
        self._rodada()
        self.assertIsNotNone(self._admin()["pending_version"])
        self.assertEqual(self._estados(), {base.MAQUINA: "pronta", "ia-2": "pronta", "ia-3": "falhou"})
        self.falhas.clear()
        service.tentar_maquina_de_novo(self.db, self.admin, self.assistente.id, "ia-3")
        self._rodada()
        dados = self._admin()
        self.assertIsNone(dados["pending_version"])
        self.assertEqual(service._config_publicada(self.db, self.assistente).instructions, "Nova.")
        self.assertFalse(dados["draft_changed"])
        self.assertTrue(self._eventos("assistant.publish_ready"))

    def test_liberar_nas_prontas_entra_com_uma_e_so_ela_atende(self):
        self.fora = {"ia-2", "ia-3"}
        self._publicar("any", instructions="Nova.", ai_device_ids=self.TODAS)
        self._rodada()
        self.assertIsNone(self._admin()["pending_version"])
        self.assertEqual(self._atendem(), [base.MAQUINA])
        self.assertEqual(self._estados()["ia-2"], "pendente")
        self.fora = set()
        self._rodada()
        self.assertEqual(self._atendem(), sorted(self.TODAS))

    def test_primeira_publicacao_fica_fora_do_ar_ate_preparar(self):
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        self.assistente.published_release_id = None
        self.db.commit()
        self._publicar("any", instructions="Primeira.")
        self.assertFalse(self._admin()["published"])
        self._rodada()
        self.assertTrue(self._admin()["published"])

    def test_maquina_excluida_nao_trava_o_todas(self):
        self._publicar("all", instructions="Nova.", ai_device_ids=[base.MAQUINA, "ia-2"])
        self.db.get(Agent, "ia-2").is_active = 0
        self._rodada()
        self.assertIsNone(self._admin()["pending_version"])

    def test_publicar_de_novo_sem_mudar_reaproveita_a_pendente(self):
        self._publicar("all", instructions="Nova.")
        pendente = self._admin()["pending_version"]
        self.assertEqual(self._admin()["next_version"], pendente)
        self._publicar("any")
        dados = self._admin()
        self.assertEqual((dados["pending_version"], dados["pending_mode"]), (pendente, "any"))

    def test_ja_pronta_entra_na_hora(self):
        self._rodada()
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        self._publicar("all")
        self.assertTrue(self._admin()["published"])
        self.assertIsNone(self._admin()["pending_version"])

    def test_cancelar_e_despublicar_limpam_a_pendente(self):
        self._publicar("all", instructions="Nova.")
        service.cancelar_publicacao(self.db, self.admin, self.assistente.id)
        self.assertIsNone(self._admin()["pending_version"])
        self.assertTrue(self._admin()["published"])
        self.assertEqual(self._erro(
            lambda: service.cancelar_publicacao(self.db, self.admin, self.assistente.id)).status_code, 409)
        self._publicar("all", instructions="Outra.")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        self._rodada()
        self.assertFalse(self._admin()["published"])

    def test_fonte_da_versao_pendente_nao_pode_ser_excluida(self):
        self._salvar(source_ids=[])
        self._publicar()
        self._publicar("all", source_ids=[self.fonte.id])
        erro = self._erro(lambda: service.excluir_fonte(self.db, self.admin, self.fonte.id))
        self.assertEqual(erro.status_code, 409)

    # ------------------------------------------------------------ máquinas

    def test_por_maquina_nao_cria_versao(self):
        self._rodada()
        versoes = self.db.query(BaboonAssistantRelease).count()
        service.adicionar_maquina(self.db, self.admin, self.assistente.id, "ia-2")
        self.assertEqual(self._atendem(), [base.MAQUINA])
        dados = self._admin()
        self.assertFalse(dados["draft_changed"])
        self.assertEqual(dados["ai_device_ids"], sorted([base.MAQUINA, "ia-2"]))
        self._rodada()
        self.assertEqual(self._atendem(), sorted([base.MAQUINA, "ia-2"]))
        self.assertEqual(self.db.query(BaboonAssistantRelease).count(), versoes)
        self._publicar()
        self.assertEqual(self.db.query(BaboonAssistantRelease).count(), versoes)

    def test_tirar_maquina_e_a_ultima_nao_sai(self):
        service.adicionar_maquina(self.db, self.admin, self.assistente.id, "ia-2")
        service.tirar_maquina(self.db, self.admin, self.assistente.id, base.MAQUINA)
        self.assertEqual(self._atendem(), ["ia-2"])
        self.assertFalse(self._admin()["draft_changed"])
        erro = self._erro(lambda: service.tirar_maquina(self.db, self.admin, self.assistente.id, "ia-2"))
        self.assertEqual(erro.status_code, 409)

    def test_por_maquina_que_nao_e_de_ia_e_recusado(self):
        base.criar_maquina_ia(self.db, "so-rpa", workload_role="rpa")
        erro = self._erro(lambda: service.adicionar_maquina(self.db, self.admin, self.assistente.id, "so-rpa"))
        self.assertEqual(erro.status_code, 422)

    def test_versao_antiga_sem_linhas_usa_a_copia_e_ganha_linhas(self):
        self.db.query(BaboonAssistantReleaseDevice).delete()
        self.db.commit()
        self.assertEqual(self._atendem(), [base.MAQUINA])
        self.assertEqual(self._estados(), {base.MAQUINA: "pendente"})
        self._rodada()
        self.assertEqual(self._estados(), {base.MAQUINA: "pronta"})

    def test_voltar_de_versao_leva_as_maquinas_de_hoje(self):
        antiga = self.assistente.published_release_id
        self._publicar(instructions="Nova.")
        service.adicionar_maquina(self.db, self.admin, self.assistente.id, "ia-2")
        service.voltar_para_versao(self.db, self.admin, self.assistente.id, antiga)
        self.assertEqual(self._atendem(), sorted([base.MAQUINA, "ia-2"]))

    def test_modo_de_execucao_mudado_prepara_de_novo(self):
        self._rodada()
        self.assertEqual(self.preparadas.count(base.MAQUINA), 1)
        self.db.get(Agent, base.MAQUINA).ai_run_mode = "sessao_aberta"
        self._rodada()
        self.assertEqual(self.preparadas.count(base.MAQUINA), 2)

    # ------------------------------------------------------------ falhas

    def test_conta_recusada_nao_e_tentada_em_outra_maquina(self):
        self.contas = {m: 7 for m in self.TODAS}
        for maquina in self.TODAS:
            self.db.get(Agent, maquina).ai_run_mode = "sem_tela"
            self.falhas[maquina] = "senha_incorreta"
        with mock.patch.object(worker, "_credencial_da_maquina", lambda agent: self.contas[agent.agent_id]):
            self._publicar("all", instructions="Nova.", ai_device_ids=self.TODAS)
            self._rodada()
            self._rodada()
        self.assertEqual(len(self.preparadas), 1)
        self.assertEqual(set(self._estados().values()), {"falhou"})

    def test_conta_em_teste_em_outra_maquina_espera(self):
        self._publicar("all", instructions="Nova.")
        with mock.patch.object(worker, "_credencial_da_maquina", lambda _agent: 7):
            self.assertIsNone(worker.pegar_proxima(self.db, set(), {7}))
            self.assertIsNotNone(worker.pegar_proxima(self.db, set(), set()))

    def test_falha_passageira_volta_para_a_fila_com_espera(self):
        self.falhas[base.MAQUINA] = "device_ocupado"
        self._publicar("all", instructions="Nova.")
        self._rodada()
        # A versão no ar e a pendente, uma vez cada.
        self.assertEqual(len(self.preparadas), 2)
        self._rodada()
        self.assertEqual(len(self.preparadas), 2)
        self.assertEqual(self._estados(), {base.MAQUINA: "pendente"})
        self.falhas.clear()
        linha = self.db.query(BaboonAssistantReleaseDevice).filter_by(
            release_id=self.assistente.pending_release_id).one()
        self.assertGreater(linha.next_attempt_at, service._utcnow())
        linha.next_attempt_at = service._utcnow() - timedelta(seconds=1)
        self._rodada()
        self.assertIsNone(self._admin()["pending_version"])

    def test_resultado_de_tentativa_velha_e_ignorado(self):
        self._publicar("all", instructions="Nova.")
        self.db.commit()
        db = self.fabrica()
        self.addCleanup(db.close)
        tarefa = worker.pegar_proxima(db, set(), set())
        linha = self.db.query(BaboonAssistantReleaseDevice).filter_by(
            release_id=tarefa.release_id, agent_id=tarefa.agent_id).one()
        linha.attempts += 1
        self.db.commit()
        self.assertFalse(worker.gravar_resultado(db, tarefa, None))

    def test_travada_volta_para_a_fila(self):
        self._publicar("all", instructions="Nova.")
        linha = self.db.query(BaboonAssistantReleaseDevice).filter_by(
            release_id=self.assistente.pending_release_id).one()
        linha.status = "instalando"
        linha.attempts = 1
        linha.updated_at = service._utcnow() - timedelta(hours=2)
        self._rodada()
        self.assertIsNone(self._admin()["pending_version"])

    def test_erro_inesperado_vira_falhou(self):
        self._publicar("all", instructions="Nova.")
        with mock.patch.object(source_remote, "preparar_maquina", side_effect=RuntimeError("x")):
            self._rodada()
        self.assertEqual(self._estados(), {base.MAQUINA: "falhou"})

    # ------------------------------------------------------------ API

    def _cliente(self, usuario):
        app = FastAPI()
        app.include_router(api.router)

        def banco():
            yield self.db

        app.dependency_overrides[api.get_db] = banco
        for dependencia in {api.get_usuario_atual}:
            app.dependency_overrides[dependencia] = lambda: usuario
        return TestClient(app)

    def test_rotas(self):
        raiz = f"/baboon/assistants/admin/assistants/{self.assistente.id}"
        cliente = self._cliente(self.admin)
        resposta = cliente.get(f"{raiz}/devices")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertNotIn("10.0.0.1", resposta.text)
        resposta = cliente.post(f"{raiz}/devices", json={"agent_id": "ia-2"})
        self.assertEqual({d["agent_id"] for d in resposta.json()["devices"]}, {base.MAQUINA, "ia-2"})
        self.assertEqual(cliente.post(f"{raiz}/devices/ia-2/retry").status_code, 200)
        self.assertEqual(cliente.delete(f"{raiz}/devices/ia-2").status_code, 200)
        self._salvar(instructions="Nova.")
        resposta = cliente.put(f"{raiz}/publication", json={"published": True, "wait_for": "all"})
        self.assertEqual(resposta.json()["pending_mode"], "all")
        self.assertEqual(cliente.delete(f"{raiz}/publication/pending").status_code, 200)
        self.assertEqual(
            cliente.put(f"{raiz}/publication", json={"published": True, "wait_for": "x"}).status_code, 422)

    def test_so_quem_gerencia_mexe_nas_maquinas(self):
        raiz = f"/baboon/assistants/admin/assistants/{self.assistente.id}"
        cliente = self._cliente(self.carla)
        self.assertEqual(cliente.post(f"{raiz}/devices", json={"agent_id": "ia-2"}).status_code, 403)
        self.assertEqual(cliente.delete(f"{raiz}/publication/pending").status_code, 403)


class PackagesTests(unittest.TestCase):
    """Pacotes de uma versão: IA, Fontes, ponte MCP e leitor de PDF."""

    setUp = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user

    def _pacotes(self, copia, **config):
        valores = {
            "pdf_reader_location": "lion", "pdf_reader": "pypdf", "pdf_reader_provider_id": None, **config}
        nomes = {pdf_remote.pacote("pypdf")[0]: "pdf", document_remote.pacote()[0]: "documentos",
                 document_wait.pacote()[0]: "espera"}
        with mock.patch.object(service, "_valores_configurados", lambda _db: valores), \
                mock.patch("baboon.ai_remote.garantir_pacote", lambda p=None: nomes[p[0]] if p else "ia"), \
                mock.patch("baboon.mcp_bridge.sha256_da_ponte", lambda: "ponte"):
            return preparo.pacotes_da_versao(self.db, copia)

    def test_ia_fontes_ponte_e_leitor(self):
        copia = dict(self.db.get(BaboonAssistantRelease, self.assistente.published_release_id).snapshot)
        self.assertEqual(self._pacotes(copia), (["ia", base.SHA], []))
        copia["mcp_servers"] = [{"server_id": 99}]
        self.assertEqual(self._pacotes(copia)[0], ["ia", base.SHA, "ponte"])
        self.assertEqual(self._pacotes(copia, pdf_reader_location="cheetah")[1], ["documentos", "pdf"])
        self.assertEqual(self._pacotes(copia, pdf_reader_location="cheetah", pdf_reader="externo")[1], ["documentos"])

    def test_leitor_externo_que_espera_prepara_o_pacote_da_espera(self):
        espera = {"cabecalho": "Operation-Location", "status": "status", "pronto": ["ok"], "falhou": ["erro"]}
        for molde, esperado in (({}, ["documentos"]), ({"espera": espera}, ["documentos", "espera"])):
            with self.subTest(molde=molde):
                provedor = BaboonAiProvider(
                    name=f"Leitor {len(molde)}", kind="openai_compatible", model="m",
                    base_url="https://docs.exemplo.test", template=molde)
                self.db.add(provedor)
                self.db.flush()
                self.assertEqual(self._pacotes(
                    {}, pdf_reader_location="cheetah", pdf_reader="externo",
                    pdf_reader_provider_id=provedor.id)[1], esperado)


class PrepararMaquinaTests(unittest.TestCase):
    """source_remote.preparar_maquina sem rede."""

    def setUp(self):
        source_remote.limpar_estado()
        self.device = source_remote.DeviceIa(
            agent_id="m", name="m", host="h", port=1, tls_cert_sha256="ab", token_encrypted="t",
            credential_id=3, modo="sem_tela",
        )
        troca = mock.patch.object(source_remote, "descriptografar_agent_token", lambda _t: "tok")
        troca.start()
        self.addCleanup(troca.stop)
        self.addCleanup(source_remote.limpar_estado)

    def test_confere_a_maquina_mesmo_se_ja_estava_marcada(self):
        source_remote._marcar_pronto(("m", "a", "sem_tela"), True)
        with mock.patch.object(source_remote._Conversa, "preparar", return_value="pronto") as chamada:
            source_remote.preparar_maquina(None, self.device, ["a"])
        chamada.assert_called_once()

    def test_opcional_que_falha_nao_derruba_mas_conta_recusada_sim(self):
        def falhar(codigo):
            def _f(conversa, sha, instalar):
                if sha == "pdf":
                    raise source_remote._Falha(codigo, 3)
                return "pronto"
            return _f
        with mock.patch.object(source_remote._Conversa, "preparar", falhar("instalacao_falhou")):
            source_remote.preparar_maquina(None, self.device, ["a"], ["pdf"])
        with mock.patch.object(source_remote._Conversa, "preparar", falhar("senha_incorreta")):
            with self.assertRaises(source_remote.PreparoFalhou) as erro:
                source_remote.preparar_maquina(None, self.device, ["a"], ["pdf"])
        self.assertEqual((erro.exception.code, erro.exception.credential_id), ("senha_incorreta", 3))


@unittest.skipUnless(
    os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true",
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class TravasNoPostgresTests(unittest.TestCase):
    """As travas FOR UPDATE ... SKIP LOCKED, que o SQLite ignora."""

    MAQUINAS = [f"ia-{i}" for i in range(6)]

    def setUp(self):
        from database import criar_banco, engine
        from sqlalchemy import text

        if "savannaz_test" not in os.environ.get("DATABASE_URL", ""):
            self.fail("Este teste exige um banco descartável do usuário savannaz_test.")

        def zerar():
            with engine.begin() as conexao:
                conexao.execute(text("DROP SCHEMA public CASCADE"))
                conexao.execute(text("CREATE SCHEMA public"))

        zerar()
        self.addCleanup(zerar)
        criar_banco()
        self.fabrica = sessionmaker(bind=engine)
        self.db = self.fabrica()
        self.addCleanup(self.db.close)
        for agent_id in self.MAQUINAS:
            base.criar_maquina_ia(self.db, agent_id)
        self.assistente = BaboonAssistant(name="Agente", instructions="", published=False)
        self.db.add(self.assistente)
        self.db.flush()
        versao = BaboonAssistantRelease(
            assistant_id=self.assistente.id, version_number=1, snapshot={"ai_devices": self.MAQUINAS},
        )
        self.db.add(versao)
        self.db.flush()
        preparo.definir_lista(self.db, versao, self.MAQUINAS)
        self.assistente.pending_release_id = versao.id
        self.assistente.pending_mode = "all"
        self.db.commit()
        self.release_id, self.assistant_id = versao.id, self.assistente.id
        worker.limpar_estado()
        self.vistas = []
        trocas = [
            mock.patch.object(source_remote, "listar_devices_ia", self._devices),
            mock.patch.object(source_remote, "preparar_maquina", self._preparar),
            mock.patch.object(preparo, "pacotes_da_versao", lambda _db, _copia: ([base.SHA], [])),
        ]
        for troca in trocas:
            troca.start()
            self.addCleanup(troca.stop)

    def _devices(self, db):
        return [
            source_remote.DeviceIa(
                agent_id=a.agent_id, name=a.name, host="h", port=1, tls_cert_sha256="ab", token_encrypted="t",
                credential_id=None, modo=source_remote._modo_do_device(a),
            )
            for a in db.query(Agent).order_by(Agent.agent_id)
        ]

    def _preparar(self, _db, device, pacotes, opcionais=(), ao_avancar=None):
        self.vistas.append(device.agent_id)
        ao_avancar()
        return True

    def test_quem_pega_ao_mesmo_tempo_nunca_pega_a_mesma(self):
        largada = threading.Barrier(4)

        def pegar(_):
            minhas = []
            with self.fabrica() as db:
                largada.wait(10)
                fim = time.monotonic() + 15
                while time.monotonic() < fim:
                    tarefa = worker.pegar_proxima(db, set(), set())
                    if tarefa is not None:
                        minhas.append(tarefa.agent_id)
                    elif not db.query(BaboonAssistantReleaseDevice).filter_by(status="pendente").count():
                        break
            return minhas

        with ThreadPoolExecutor(4) as pool:
            pegas = [i for lista in pool.map(pegar, range(4)) for i in lista]
        self.assertEqual(sorted(pegas), self.MAQUINAS)

    def test_linha_travada_por_outro_e_pulada(self):
        with self.fabrica() as outra:
            outra.query(BaboonAssistantReleaseDevice).filter_by(agent_id="ia-0").with_for_update().one()
            tarefa = worker.pegar_proxima(self.db, set(), set())
            worker.arrumar(self.db)
            outra.rollback()
        self.assertEqual(tarefa.agent_id, "ia-1")

    def test_rodada_com_varias_ao_mesmo_tempo_poe_no_ar_uma_vez(self):
        worker.rodada(session_factory=self.fabrica, paralelas=3)
        self.db.expire_all()
        assistente = self.db.get(BaboonAssistant, self.assistant_id)
        self.assertEqual(sorted(self.vistas), self.MAQUINAS)
        self.assertTrue(assistente.published)
        self.assertEqual((assistente.published_release_id, assistente.pending_release_id), (self.release_id, None))
        self.assertEqual(
            self.db.query(BaboonAssistantAuditEvent).filter_by(event="assistant.publish_ready").count(), 1
        )

    def test_publicada_sem_linhas_ganha_a_lista_da_copia(self):
        self.db.query(BaboonAssistantReleaseDevice).delete()
        assistente = self.db.get(BaboonAssistant, self.assistant_id)
        assistente.published, assistente.published_release_id = True, self.release_id
        assistente.pending_release_id = assistente.pending_mode = None
        self.db.commit()
        worker.arrumar(self.db)
        self.assertEqual([i.agent_id for i in preparo.linhas(self.db, self.release_id)], self.MAQUINAS)


if __name__ == "__main__":
    unittest.main()
