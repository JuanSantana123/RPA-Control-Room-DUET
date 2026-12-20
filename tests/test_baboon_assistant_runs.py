"""Execuções dos agentes: cada pergunta vira uma execução com etapas.

- a execução guarda estado, etapas (IA, função de Fonte, Conhecimento,
  aprovação) e tentativas por máquina; nunca o texto da pergunta;
- cancelar para a pergunta na próxima etapa;
- a ocupação de cada máquina vem das etapas em andamento no banco;
- execução que ficou rodando quando o Lion parou vira "interrompida".
"""

import unittest
from datetime import datetime, timedelta
from unittest import mock

import test_baboon_acting_assistants as acting
import test_baboon_assistants as base

from baboon import assistant_runs as runs
from baboon import source_remote, sources
from baboon import assistants_service as service
from models import BaboonAssistantRun, BaboonAssistantRunStep
from schemas.baboon_assistants import ConversationDetail


def _device(agent_id):
    return source_remote.DeviceIa(
        agent_id=agent_id, name=f"VM {agent_id}", host="10.0.0.1", port=8443, tls_cert_sha256="ab" * 32,
        token_encrypted="t", credential_id=1, modo="sem_tela", max_concurrent=4,
    )


class AssistantRunsTests(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown_base = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar

    def setUp(self):
        self.setUp_base()
        source_remote.limpar_estado()
        runs.limpar_estado()
        self.saidas = []

    def tearDown(self):
        source_remote.limpar_estado()
        runs.limpar_estado()
        self.tearDown_base()

    # ------------------------------------------------------------ auxiliares

    def _maquinas(self, *devices, executar=None):
        def executar_padrao(*_a):
            return b"saida"

        return [
            mock.patch.object(source_remote, "listar_devices_ia", lambda _db: list(devices)),
            mock.patch.object(source_remote, "_executar_no_device", executar or executar_padrao),
            mock.patch.object(source_remote, "descriptografar_agent_token", lambda t: "claro"),
            mock.patch.object(source_remote, "soltar_banco", lambda db: None),
        ]

    def _com(self, patches, chamada):
        for patch in patches:
            patch.start()
        try:
            return chamada()
        finally:
            for patch in patches:
                patch.stop()

    def _responder_chamando_ia(self, vezes=1, depois=None):
        original = service.ai_provider.responder

        def responder(**kwargs):
            for _ in range(vezes):
                kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            if depois is not None:
                depois(kwargs)
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder)

    def _execucoes(self):
        self.db.expire_all()
        return self.db.query(BaboonAssistantRun).order_by(BaboonAssistantRun.id).all()

    def _etapas(self, run_id=None):
        self.db.expire_all()
        consulta = self.db.query(BaboonAssistantRunStep)
        if run_id is not None:
            consulta = consulta.filter(BaboonAssistantRunStep.run_id == run_id)
        return consulta.order_by(BaboonAssistantRunStep.id).all()

    # ------------------------------------------------------------ ciclo

    def test_pergunta_vira_execucao_concluida_com_etapa_da_ia(self):
        resposta = self._com(
            self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia()],
            lambda: self._perguntar(self.ana),
        )
        [execucao] = self._execucoes()
        self.assertEqual(execucao.status, "concluida")
        self.assertEqual(execucao.user_id, self.ana.id)
        self.assertEqual(execucao.assistant_id, self.assistente.id)
        self.assertEqual(execucao.assistant_name, self.assistente.name)
        self.assertEqual(execucao.conversation_id, resposta["conversation"]["id"])
        self.assertFalse(execucao.is_draft)
        self.assertIsNotNone(execucao.finished_at)
        self.assertIsNotNone(execucao.duration_ms)
        [etapa] = self._etapas(execucao.id)
        self.assertEqual((etapa.kind, etapa.status, etapa.agent_id, etapa.attempt), ("ia", "ok", base.MAQUINA, 1))
        self.assertEqual(etapa.device_name, f"VM {base.MAQUINA}")
        self.assertIsNotNone(etapa.duration_ms)

    def test_funcao_da_fonte_vira_etapa_com_o_nome(self):
        def ferramenta(sha, nome, permitidas, texto, config, credencial, timeout=20, executor=None, age=False):
            executor(sha, {"operacao": "ferramenta", "funcao": "buscar_ferias"}, timeout, 1000)
            return sources.ToolOutput(resultados=[])

        self._com(
            self._maquinas(_device(base.MAQUINA)) + [
                mock.patch.object(service.sources, "executar_ferramenta", ferramenta),
            ],
            lambda: self._perguntar(self.ana),
        )
        [execucao] = self._execucoes()
        fontes = [e for e in self._etapas(execucao.id) if e.kind == "fonte"]
        self.assertEqual([(e.name, e.status) for e in fontes], [("buscar_ferias", "ok")])

    def test_conversa_traz_a_ultima_execucao_da_propria_pessoa(self):
        def ferramenta(sha, nome, permitidas, texto, config, credencial, timeout=20, executor=None, age=False):
            for _ in range(2):
                executor(sha, {"operacao": "ferramenta", "funcao": "buscar_ferias"}, timeout, 1000)
            return sources.ToolOutput(resultados=[])

        resposta = self._com(
            self._maquinas(_device(base.MAQUINA)) + [
                mock.patch.object(service.sources, "executar_ferramenta", ferramenta),
            ],
            lambda: self._perguntar(self.ana),
        )
        conversa = service.obter_conversa(self.db, self.ana, resposta["conversation"]["id"])
        ultima = ConversationDetail(**conversa).last_run
        self.assertEqual(ultima.status, "concluida")
        self.assertIsNotNone(ultima.duration_ms)
        # A mesma função chamada duas vezes aparece uma vez; nada de máquina nem erro técnico.
        self.assertEqual([(t.kind, t.name) for t in ultima.tools], [("fonte", "buscar_ferias")])
        self.assertEqual(set(conversa["last_run"]), {"status", "started_at", "duration_ms", "tools"})

    def test_conversa_sem_execucao_guardada_fica_sem_resumo(self):
        resposta = self._perguntar(self.ana)
        self.db.query(BaboonAssistantRunStep).delete()
        self.db.query(BaboonAssistantRun).delete()
        self.db.commit()
        conversa = service.obter_conversa(self.db, self.ana, resposta["conversation"]["id"])
        self.assertIsNone(ConversationDetail(**conversa).last_run)

    def test_tentativa_em_outra_maquina_fica_registrada(self):
        def executar(conversa, *_a):
            if conversa.device.agent_id == "ia-a":
                raise source_remote._Falha("device_ocupado")
            return b"saida"

        # Executor sem lista de máquinas permitidas: as duas entram.
        self._com(
            self._maquinas(_device("ia-a"), _device("ia-b"), executar=executar),
            lambda: source_remote.ExecutorRemoto(self.db)("a" * 64, {}, 20, 1000),
        )
        etapas = sorted(
            (e.agent_id, e.attempt, e.status, e.error_code)
            for e in self.db.query(BaboonAssistantRunStep).filter(BaboonAssistantRunStep.run_id.is_(None))
        )
        self.assertEqual(etapas, [("ia-a", 1, "falhou", "device_ocupado"), ("ia-b", 2, "ok", None)])

    def test_falha_vira_execucao_falhou_com_aviso_seguro(self):
        def falhar(_kwargs):
            raise service.ai_provider.ProviderError("chave_invalida")

        erro = self._com(
            self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia(depois=falhar)],
            lambda: self._status(lambda: self._perguntar(self.ana)),
        )
        self.assertEqual(erro, 502)
        [execucao] = self._execucoes()
        self.assertEqual(execucao.status, "falhou")
        self.assertEqual(execucao.error_code, "chave_invalida")
        self.assertEqual(execucao.error_message, service.PROVIDER_ERROR_MESSAGES["chave_invalida"])
        self.assertIsNotNone(execucao.finished_at)
        # A etapa da IA terminou antes da falha e continua registrada.
        self.assertEqual([e.status for e in self._etapas(execucao.id)], ["ok"])

    def test_execucao_nao_guarda_o_texto_da_pergunta(self):
        self._com(
            self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia()],
            lambda: self._perguntar(self.ana, pergunta="segredo-da-pergunta"),
        )
        linhas = [*self._execucoes(), *self._etapas()]
        for linha in linhas:
            for coluna in linha.__table__.columns:
                self.assertNotIn("segredo-da-pergunta", str(getattr(linha, coluna.name)))

    def test_pergunta_sem_acesso_nao_cria_execucao(self):
        self.assertEqual(self._status(lambda: self._perguntar(self.bruno)), 404)
        self.assertEqual(self._execucoes(), [])

    def test_rascunho_marca_a_execucao(self):
        self._com(
            self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia()],
            lambda: service.enviar_pergunta(
                self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                question="Teste?", draft=True,
            ),
        )
        [execucao] = self._execucoes()
        self.assertTrue(execucao.is_draft)

    # ------------------------------------------------------------ cancelar

    def test_cancelar_para_na_proxima_etapa(self):
        chave = "0f0e0d0c-0b0a-4908-8706-050403020100"

        def cancelar(_kwargs):
            service.cancelar_execucao(self.db, self.ana, run_key=chave)

        def responder(**kwargs):
            kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            cancelar(kwargs)
            kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            raise AssertionError("não devia chegar aqui")

        erro = self._com(
            self._maquinas(_device(base.MAQUINA)) + [mock.patch.object(service.ai_provider, "responder", responder)],
            lambda: self._erro(lambda: service.enviar_pergunta(
                self.db, self.ana, assistant_id=self.assistente.id, conversation_id=None,
                question="Quantos dias?", run_key=chave,
            )),
        )
        self.assertEqual((erro.status_code, erro.message), (409, "A pergunta foi cancelada."))
        [execucao] = self._execucoes()
        self.assertEqual(execucao.status, "cancelada")
        self.assertEqual(execucao.run_key, chave)
        self.assertEqual([e.status for e in self._etapas(execucao.id)], ["ok"])

    def test_cancelar_execucao_de_outra_pessoa_nao_vale(self):
        chave = "1f0e0d0c-0b0a-4908-8706-050403020100"
        vistos = {}

        def responder(**kwargs):
            vistos["status"] = self._status(lambda: service.cancelar_execucao(self.db, self.bruno, run_key=chave))
            return base_responder(**kwargs)

        base_responder = service.ai_provider.responder
        self._com(
            self._maquinas(_device(base.MAQUINA)) + [mock.patch.object(service.ai_provider, "responder", responder)],
            lambda: service.enviar_pergunta(
                self.db, self.ana, assistant_id=self.assistente.id, conversation_id=None,
                question="Quantos dias?", run_key=chave,
            ),
        )
        self.assertEqual(vistos["status"], 404)
        self.assertEqual(self._execucoes()[0].status, "concluida")

    def test_cancelar_execucao_que_ja_terminou_avisa(self):
        self._com(
            self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia()],
            lambda: self._perguntar(self.ana),
        )
        [execucao] = self._execucoes()
        erro = self._erro(lambda: service.cancelar_execucao(self.db, self.ana, run_id=execucao.id))
        self.assertEqual((erro.status_code, erro.message), (409, "Esta execução já terminou."))

    def test_run_key_invalida_e_recusada(self):
        erro = self._erro(lambda: service.enviar_pergunta(
            self.db, self.ana, assistant_id=self.assistente.id, conversation_id=None,
            question="Quantos dias?", run_key="nao-e-uuid",
        ))
        self.assertEqual(erro.status_code, 422)

    # ------------------------------------------------------------ ocupação

    def test_ocupacao_conta_a_etapa_em_andamento(self):
        vistos = []

        def executar(*_a):
            vistos.append(runs.ocupacao_por_device(self.db))
            return b"saida"

        self._com(
            self._maquinas(_device(base.MAQUINA), executar=executar) + [self._responder_chamando_ia()],
            lambda: self._perguntar(self.ana),
        )
        self.assertEqual(vistos, [{base.MAQUINA: 1}])
        self.assertEqual(runs.ocupacao_por_device(self.db), {})

    def test_testar_fonte_ocupa_a_maquina_sem_virar_execucao(self):
        vistos = []

        def executar(*_a):
            vistos.append(runs.ocupacao_por_device(self.db))
            return b"saida"

        executor = source_remote.ExecutorRemoto(self.db)
        self._com(
            self._maquinas(_device(base.MAQUINA), executar=executar),
            lambda: executor("a" * 64, {"operacao": "preparar"}, 20, 1000),
        )
        self.assertEqual(vistos, [{base.MAQUINA: 1}])
        self.assertEqual(self._execucoes(), [])
        [etapa] = self._etapas()
        self.assertIsNone(etapa.run_id)
        self.assertEqual(etapa.status, "ok")

    def test_executor_sem_banco_nao_registra(self):
        executor = source_remote.ExecutorRemoto(None, devices=[_device(base.MAQUINA)])
        self._com(self._maquinas(_device(base.MAQUINA)), lambda: executor("a" * 64, {}, 20, 1000))
        self.assertEqual(self._etapas(), [])

    def test_espera_na_fila_marca_a_execucao_e_as_maquinas(self):
        vistos = []

        def responder(**kwargs):
            runs.marcar_na_fila(self.db, True, [base.MAQUINA])
            vistos.append((self._execucoes()[0].status, runs.na_fila_por_device(self.db)))
            runs.marcar_na_fila(self.db, False)
            kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            return original(**kwargs)

        original = service.ai_provider.responder
        self._com(
            self._maquinas(_device(base.MAQUINA)) + [mock.patch.object(service.ai_provider, "responder", responder)],
            lambda: self._perguntar(self.ana),
        )
        self.assertEqual(vistos, [("na_fila", {base.MAQUINA: 1})])
        self.assertEqual(self._execucoes()[0].status, "concluida")
        self.assertEqual(runs.na_fila_por_device(self.db), {})

    # ------------------------------------------------------------ Lion parou

    def test_ao_iniciar_o_lion_o_que_rodava_vira_interrompida(self):
        agora = datetime.utcnow()
        rodando = BaboonAssistantRun(assistant_id=self.assistente.id, status="rodando", started_at=agora)
        fila = BaboonAssistantRun(assistant_id=self.assistente.id, status="na_fila", started_at=agora)
        esperando = BaboonAssistantRun(
            assistant_id=self.assistente.id, status="aguardando_aprovacao", started_at=agora,
        )
        self.db.add_all([rodando, fila, esperando])
        self.db.commit()
        self.db.add(BaboonAssistantRunStep(
            run_id=rodando.id, position=1, kind="ia", agent_id=base.MAQUINA, status="rodando", started_at=agora,
        ))
        self.db.add(BaboonAssistantRunStep(
            run_id=None, position=1, kind="fonte", agent_id=base.MAQUINA, status="rodando", started_at=agora,
        ))
        self.db.commit()

        self.assertEqual(runs.marcar_interrompidas(self.db), 2)
        estados = {e.id: e.status for e in self._execucoes()}
        self.assertEqual(estados[rodando.id], "interrompida")
        self.assertEqual(estados[fila.id], "interrompida")
        # A espera por aprovação sobrevive: a ação continua com prazo.
        self.assertEqual(estados[esperando.id], "aguardando_aprovacao")
        self.assertEqual({e.status for e in self._etapas()}, {"interrompida"})
        self.assertEqual(runs.ocupacao_por_device(self.db), {})

    # ------------------------------------------------------------ guarda

    def test_limpeza_apaga_execucoes_antigas(self):
        velha = datetime.utcnow() - timedelta(days=service.retention_days() + 1)
        antiga = BaboonAssistantRun(assistant_id=self.assistente.id, status="concluida", started_at=velha)
        nova = BaboonAssistantRun(assistant_id=self.assistente.id, status="concluida", started_at=datetime.utcnow())
        self.db.add_all([antiga, nova])
        self.db.commit()
        self.db.add(BaboonAssistantRunStep(run_id=antiga.id, position=1, kind="ia", status="ok", started_at=velha))
        self.db.add(BaboonAssistantRunStep(run_id=None, position=1, kind="fonte", status="ok", started_at=velha))
        self.db.commit()

        service.limpar_conversas_antigas(self.db, forcar=True)
        self.assertEqual([e.id for e in self._execucoes()], [nova.id])
        self.assertEqual(self._etapas(), [])

    # ------------------------------------------------------------ registro nunca derruba

    def test_falha_ao_gravar_etapa_nao_derruba_a_pergunta(self):
        with mock.patch.object(runs, "_inserir_etapa", side_effect=RuntimeError("banco")):
            resposta = self._com(
                self._maquinas(_device(base.MAQUINA)) + [self._responder_chamando_ia()],
                lambda: self._perguntar(self.ana),
            )
        self.assertEqual(resposta["status"], "answered")

    def _erro(self, chamada):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            chamada()
        return contexto.exception



class AssistantRunsApprovalTests(unittest.TestCase):
    """Aprovação dentro da execução: esperar, aprovar, negar, vencer, cancelar."""

    setUp_base = base.AssistantsServiceTests.setUp
    tearDown_base = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _fake = acting.ActingAssistantsTests._fake
    _nomes = acting.ActingAssistantsTests._nomes
    _ultima = acting.ActingAssistantsTests._ultima
    _rodada = acting.ActingAssistantsTests._rodada
    _pedido = acting.ActingAssistantsTests._pedido
    _agente = acting.ActingAssistantsTests._agente
    _perguntar = acting.ActingAssistantsTests._perguntar
    _decidir = acting.ActingAssistantsTests._decidir
    _conversa = acting.ActingAssistantsTests._conversa
    _eventos = acting.ActingAssistantsTests._eventos

    def setUp(self):
        runs.limpar_estado()
        acting.ActingAssistantsTests.setUp(self)

    def tearDown(self):
        runs.limpar_estado()
        self.tearDown_base()

    def _execucoes(self):
        self.db.expire_all()
        return self.db.query(BaboonAssistantRun).order_by(BaboonAssistantRun.id).all()

    def _aprovacao(self, execucao):
        etapas = (
            self.db.query(BaboonAssistantRunStep)
            .filter(BaboonAssistantRunStep.run_id == execucao.id, BaboonAssistantRunStep.kind == "aprovacao")
            .order_by(BaboonAssistantRunStep.position, BaboonAssistantRunStep.id)
            .all()
        )
        return [(e.name, e.status) for e in etapas]

    def _esperando(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido())]
        resultado = self._perguntar(assistente)
        self.assertEqual(resultado["status"], "awaiting_approval")
        return assistente, resultado["conversation"]["id"]

    def test_pedido_de_aprovacao_deixa_a_execucao_esperando(self):
        _, conversa = self._esperando()
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "aguardando_aprovacao")
        self.assertEqual(execucao.conversation_id, conversa)
        self.assertIsNone(execucao.finished_at)
        self.assertEqual([s for _, s in self._aprovacao(execucao)], ["aguardando"])

    def test_aprovar_continua_a_mesma_execucao(self):
        _, conversa = self._esperando()
        self.rodadas = [self._rodada("Enviado.")]
        self._decidir(conversa, aprovar=True)
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "concluida")
        self.assertIsNotNone(execucao.finished_at)
        self.assertEqual([s for _, s in self._aprovacao(execucao)], ["aprovada"])

    def test_negar_registra_a_etapa_negada(self):
        _, conversa = self._esperando()
        self.rodadas = [self._rodada("Ok, nao enviei.")]
        self._decidir(conversa, aprovar=False)
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "concluida")
        self.assertEqual([s for _, s in self._aprovacao(execucao)], ["negada"])

    def test_aprovacao_vencida_cancela_a_execucao(self):
        _, conversa = self._esperando()
        linha = self._conversa(conversa)
        linha.pending_expires_at = service._utcnow() - timedelta(seconds=1)
        self.db.commit()
        self.assertEqual(service.vencer_aprovacoes(self.db), 1)
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "cancelada")
        self.assertEqual(execucao.error_code, "aprovacao_vencida")
        self.assertIsNotNone(execucao.finished_at)
        self.assertEqual([s for _, s in self._aprovacao(execucao)], ["cancelada"])

    def test_cancelar_execucao_esperando_nega_a_acao_e_encerra_a_sessao(self):
        _, conversa = self._esperando()
        (execucao,) = self._execucoes()
        service.cancelar_execucao(self.db, self.chefe, run_id=execucao.id)
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "cancelada")
        self.assertEqual([s for _, s in self._aprovacao(execucao)], ["cancelada"])
        self.assertEqual(self._ultima("cancelar")["aprovacao"]["id"], "a1")
        linha = self._conversa(conversa)
        self.assertIsNone(linha.pending_action)
        self.assertIsNone(linha.provider_state)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["canceled"])
        self.assertEqual(self._status(lambda: self._decidir(conversa)), 409)

    def test_cancelar_durante_a_sessao_devolve_409_e_fecha_a_execucao(self):
        assistente = self._agente()

        def rodada_cancelada(**_kw):
            raise runs.ExecucaoCancelada()

        self.rodadas = [rodada_cancelada]
        self.assertEqual(self._status(lambda: self._perguntar(assistente)), 409)
        (execucao,) = self._execucoes()
        self.assertEqual(execucao.status, "cancelada")
        self.assertIsNotNone(execucao.finished_at)
        self.assertEqual([e.outcome for e in self._eventos("chat.ask")][-1:], ["canceled"])



class AssistantRunsListingTests(unittest.TestCase):
    """Tela Execuções e ocupação das máquinas, lidas do banco."""

    setUp_base = base.AssistantsServiceTests.setUp
    tearDown_base = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status

    def setUp(self):
        self.setUp_base()
        runs.limpar_estado()
        self.auditor = self._user("auditor", self._role("Auditoria", [("Assistants", "audit")]))
        self.agora = datetime(2026, 12, 17, 12, 0, 0)

    def tearDown(self):
        runs.limpar_estado()
        self.tearDown_base()

    def _run(self, usuario, status="concluida", minutos=0, **campos):
        linha = BaboonAssistantRun(
            assistant_id=self.assistente.id, assistant_name="RH", user_id=usuario.id, user_name=usuario.username,
            status=status, is_draft=False, cancel_requested=False,
            started_at=self.agora + timedelta(minutes=minutos), **campos,
        )
        self.db.add(linha)
        self.db.commit()
        return linha

    def _etapa(self, run_id, posicao, status="ok", agent_id=base.MAQUINA, kind="ia", **campos):
        self.db.add(BaboonAssistantRunStep(
            run_id=run_id, position=posicao, kind=kind, agent_id=agent_id, status=status,
            started_at=self.agora, **campos,
        ))
        self.db.commit()

    def test_quem_so_usa_ve_apenas_as_proprias_execucoes(self):
        da_ana = self._run(self.ana)
        self._run(self.bruno)
        itens, total = service.listar_execucoes(self.db, self.ana)
        self.assertEqual(([i.id for i in itens], total), ([da_ana.id], 1))

    def test_quem_gerencia_ou_audita_ve_todas_as_mais_novas_primeiro(self):
        primeira = self._run(self.ana, minutos=0)
        segunda = self._run(self.bruno, minutos=5)
        for usuario in (self.admin, self.auditor):
            itens, total = service.listar_execucoes(self.db, usuario)
            self.assertEqual(([i.id for i in itens], total), ([segunda.id, primeira.id], 2))

    def test_filtros_por_estado_agente_e_periodo(self):
        self._run(self.ana, status="falhou", minutos=0)
        rodando = self._run(self.ana, status="rodando", minutos=10)
        itens, _ = service.listar_execucoes(self.db, self.admin, status="rodando")
        self.assertEqual([i.id for i in itens], [rodando.id])
        itens, _ = service.listar_execucoes(self.db, self.admin, assistant_id=self.assistente.id + 99)
        self.assertEqual(itens, [])
        itens, _ = service.listar_execucoes(
            self.db, self.admin, start=self.agora + timedelta(minutes=5), end=self.agora + timedelta(minutes=15),
        )
        self.assertEqual([i.id for i in itens], [rodando.id])
        self.assertEqual(self._status(lambda: service.listar_execucoes(self.db, self.admin, status="perdida")), 422)

    def test_paginacao(self):
        ids = [self._run(self.ana, minutos=m).id for m in range(3)]
        itens, total = service.listar_execucoes(self.db, self.ana, limit=2, offset=1)
        self.assertEqual(([i.id for i in itens], total), ([ids[1], ids[0]], 3))

    def test_detalhe_traz_as_etapas_em_ordem(self):
        execucao = self._run(self.ana)
        self._etapa(execucao.id, 2, kind="fonte", name="ferias", status="falhou", error_code="device_ocupado", attempt=1)
        self._etapa(execucao.id, 1)
        linha, etapas = service.obter_execucao(self.db, self.ana, execucao.id)
        self.assertEqual(linha.id, execucao.id)
        self.assertEqual([(e.position, e.kind) for e in etapas], [(1, "ia"), (2, "fonte")])
        dados = service.serializar_execucao(linha, etapas)
        self.assertEqual(dados["steps"][1]["name"], "ferias")
        self.assertEqual(dados["steps"][1]["error_code"], "device_ocupado")
        self.assertTrue(dados["can_cancel"] is False)

    def test_detalhe_de_outra_pessoa_e_404_e_quem_gerencia_ve(self):
        execucao = self._run(self.bruno)
        self.assertEqual(self._status(lambda: service.obter_execucao(self.db, self.ana, execucao.id)), 404)
        self.assertEqual(service.obter_execucao(self.db, self.admin, execucao.id)[0].id, execucao.id)
        self.assertEqual(service.obter_execucao(self.db, self.auditor, execucao.id)[0].id, execucao.id)

    def test_pode_cancelar_so_em_andamento_e_quem_pode(self):
        execucao = self._run(self.ana, status="rodando")
        self.assertTrue(service.serializar_execucao(execucao, [], pode_cancelar=True)["can_cancel"])
        self.assertFalse(service.serializar_execucao(execucao, [], pode_cancelar=False)["can_cancel"])
        fim = self._run(self.ana, status="concluida")
        self.assertFalse(service.serializar_execucao(fim, [], pode_cancelar=True)["can_cancel"])

    def test_ocupacao_das_maquinas_de_ia(self):
        base.criar_maquina_ia(self.db, "ia-cheia", name="VM cheia", ai_max_concurrent=2, workload_role="rpa_ai")
        base.criar_maquina_ia(self.db, "ia-manutencao", accepting_work=False, maintenance_reason="Disco")
        base.criar_maquina_ia(self.db, "ia-removida", is_active=0)
        base.criar_maquina_ia(self.db, "so-rpa", workload_role="rpa")
        execucao = self._run(self.ana, status="rodando")
        self._etapa(execucao.id, 1, status="rodando", agent_id="ia-cheia")
        self._etapa(None, 1, status="rodando", agent_id="ia-cheia", kind="fonte")
        self._etapa(execucao.id, 2, status="ok", agent_id="ia-cheia")
        self._run(self.ana, status="na_fila", queue_devices=["ia-cheia", base.MAQUINA])

        with mock.patch.object(service, "_robos_rodando", lambda _db, ids: {"ia-cheia": "Robo Folha"}):
            maquinas = {m["agent_id"]: m for m in service.ocupacao_das_maquinas(self.db)}

        self.assertEqual(sorted(maquinas), ["ia-cheia", "ia-manutencao", base.MAQUINA])
        cheia = maquinas["ia-cheia"]
        self.assertEqual(
            (cheia["name"], cheia["workload_role"], cheia["running"], cheia["limit"], cheia["waiting"], cheia["robot_name"]),
            ("VM cheia", "rpa_ai", 2, 2, 1, "Robo Folha"),
        )
        self.assertTrue(cheia["accepting_work"])
        self.assertEqual((maquinas[base.MAQUINA]["running"], maquinas[base.MAQUINA]["waiting"]), (0, 1))
        manutencao = maquinas["ia-manutencao"]
        self.assertFalse(manutencao["accepting_work"])
        self.assertEqual(manutencao["maintenance_reason"], "Disco")


if __name__ == "__main__":
    unittest.main()
