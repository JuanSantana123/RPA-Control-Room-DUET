"""Assistentes que agem: "Pode agir", Aprovar/Negar e vencimento.

O provedor de sessão (passos) é simulado: o motor de verdade tem os
próprios testes em test_baboon_provider_session.py. Nada aqui chama a
rede, lê o ambiente real ou usa uma chave de verdade.
"""

import base64
import unittest
from datetime import timedelta
from unittest import mock

import test_baboon_assistants as base

from baboon import provider_session
from baboon import provider_template
from baboon import assistants_service as service
from baboon import ai_provider
from models import BaboonAssistant, BaboonAssistantAuditEvent, BaboonConversation, BaboonMessage, BaboonSource
from schemas.baboon_assistants import AskResult, ConversationDetail, ProviderItem


CHAVE = "sk-teste-falsa-123"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()
CONFIRMAR = service.CONFIRMACAO_PODE_AGIR


class ActingAssistantsTests(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status

    def setUp(self):
        self.setUp_base()
        self.agir_role = self._role("Agir", [("Assistants", "manage"), ("Assistants", "use"), ("Assistants", "act")])
        self.chefe = self._user("chefe", self.agir_role)
        self.agentes = service.salvar_provedor(
            self.db, self.chefe, provider_id=None, name="Agentes", model="computer-use-1", api_key=CHAVE,
            base_url="https://api.openai.com/v1", template=provider_template.molde_pronto("openai_agents"),
            acts=True,
        )
        self.chamadas = []
        self.rodadas = []
        self.patches_sessao = [
            mock.patch.object(service.provider_session, "perguntar", self._fake("perguntar")),
            mock.patch.object(service.provider_session, "decidir", self._fake("decidir")),
            mock.patch.object(service.provider_session, "encerrar", self._fake("encerrar")),
            mock.patch.object(service.provider_session, "cancelar", self._fake("cancelar")),
            mock.patch.object(service.provider_session, "testar_conexao", self._fake("testar_conexao")),
        ]
        for patch in self.patches_sessao:
            patch.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches_sessao])

    # ------------------------------------------------------------ auxiliares

    def _fake(self, nome):
        def funcao(*args, **kwargs):
            self.chamadas.append((nome, kwargs or args))
            if nome in ("perguntar", "decidir"):
                rodada = self.rodadas.pop(0)
                if isinstance(rodada, Exception):
                    raise rodada
                if callable(rodada):
                    return rodada(**kwargs)
                return rodada
            return None

        return funcao

    def _nomes(self):
        return [nome for nome, _ in self.chamadas]

    def _ultima(self, nome):
        return [kw for n, kw in self.chamadas if n == nome][-1]

    def _rodada(self, texto="Feito.", aprovacao=None, imagens=(), sessao="sess_1"):
        return provider_session.Rodada(
            text=texto, model="computer-use-1", imagens=list(imagens), aprovacao=aprovacao,
            estado={"guardados": {"sessao": sessao}},
        )

    def _pedido(self, ident="a1", imagem=PNG):
        return provider_session.Aprovacao(tipo="provedor", id=ident, descricao="Clicar em Enviar", imagem=imagem)

    def _agente(self, can_act=True, usuario=None, **campos):
        dados = {
            "name": "Agente", "description": None, "instructions": "Aja com cuidado.",
            "provider_id": self.agentes.id, "role_ids": [self.ti.id, self.agir_role.id], "source_ids": [],
            "can_act": can_act, "confirmation": CONFIRMAR if can_act else None, "ai_device_ids": [base.MAQUINA],
        }
        dados.update(campos)
        assistente = service.salvar_assistente(self.db, usuario or self.chefe, assistant_id=None, **dados)
        service.publicar_assistente(self.db, usuario or self.chefe, assistente.id, True)
        return assistente

    def _perguntar(self, assistente, usuario=None, conversa=None, pergunta="Mande o e-mail."):
        return service.enviar_pergunta(
            self.db, usuario or self.chefe, assistant_id=assistente.id, conversation_id=conversa, question=pergunta
        )

    def _decidir(self, conversa, aprovar=True, usuario=None):
        return service.decidir_acao(self.db, usuario or self.chefe, conversa, approve=aprovar)

    def _conversa(self, conversa_id):
        self.db.expire_all()
        return self.db.get(BaboonConversation, conversa_id)

    def _eventos(self, evento):
        return self.db.query(BaboonAssistantAuditEvent).filter(BaboonAssistantAuditEvent.event == evento).all()

    # ------------------------------------------------------------ provedor

    def test_molde_de_sessao_salva_lista_e_testa_pelo_motor_de_sessao(self):
        ids = [m["id"] for m in service.moldes_prontos()]
        self.assertIn("openai_agents", ids)
        item = ProviderItem(**service.serializar_provedor(self.agentes))
        self.assertTrue(item.acts)
        with mock.patch.object(service.ai_provider, "testar_conexao") as classico:
            service.testar_provedor(self.db, self.chefe, self.agentes.id)
        classico.assert_not_called()
        self.assertEqual(self._nomes(), ["testar_conexao"])
        self.assertEqual(self.chamadas[0][1][1], CHAVE)

    def test_provedor_classico_continua_no_motor_antigo(self):
        with mock.patch.object(service.ai_provider, "testar_conexao") as classico:
            service.testar_provedor(self.db, self.admin, self.provedor.id)
        classico.assert_called_once()
        self.assertEqual(self._nomes(), [])

    # ------------------------------------------------------------ Pode agir

    def test_ligar_pode_agir_exige_permissao_e_confirmacao(self):
        self.assertEqual(self._status(lambda: self._agente(usuario=self.admin)), 403)
        self.assertEqual(self._status(lambda: self._agente(confirmation="pode agir")), 422)
        assistente = self._agente()
        self.assertTrue(self.db.get(BaboonAssistant, assistente.id).can_act)
        self.assertEqual(len(self._eventos("assistant.can_act")), 1)

    def test_manter_pode_agir_ligado_nao_pede_confirmacao_de_novo(self):
        assistente = self._agente()
        service.salvar_assistente(
            self.db, self.chefe, assistant_id=assistente.id, name="Agente", description=None,
            instructions="Outra.", provider_id=self.agentes.id, role_ids=[self.ti.id], source_ids=[],
        )
        self.assertTrue(self.db.get(BaboonAssistant, assistente.id).can_act)

    def test_quem_nao_tem_act_desliga_mas_nao_liga(self):
        assistente = self._agente()
        service.salvar_assistente(
            self.db, self.admin, assistant_id=assistente.id, name="Agente", description=None,
            instructions="x", provider_id=self.provedor.id, role_ids=[self.ti.id], source_ids=[], can_act=False,
        )
        self.assertFalse(self.db.get(BaboonAssistant, assistente.id).can_act)

    def test_provedor_que_age_sem_pode_agir_e_recusado(self):
        self.assertEqual(self._status(lambda: self._agente(can_act=False)), 422)

    def test_marcar_provedor_como_age_recusa_se_assistente_sem_pode_agir_usa(self):
        def marcar():
            service.salvar_provedor(
                self.db, self.chefe, provider_id=self.provedor.id, name="Claude", model="claude-opus-5-5",
                api_key=None, base_url=service.ANTHROPIC_BASE_URL, template=self.provedor.template, acts=True,
            )

        self.assertEqual(self._status(marcar), 409)

    def test_voltar_para_versao_respeita_pode_agir(self):
        assistente = self._agente()
        v1 = service.listar_versoes_do_assistente(self.db, self.chefe, assistente.id)[0]["id"]
        service.salvar_assistente(
            self.db, self.chefe, assistant_id=assistente.id, name="Agente", description=None, instructions="x",
            provider_id=self.provedor.id, role_ids=[self.ti.id], source_ids=[], can_act=False,
        )
        service.publicar_assistente(self.db, self.chefe, assistente.id, True)
        # Voltar para a versão que age pede a permissão act.
        self.assertEqual(
            self._status(lambda: service.voltar_para_versao(self.db, self.admin, assistente.id, v1)), 403
        )
        service.voltar_para_versao(self.db, self.chefe, assistente.id, v1)

    def test_publicar_rascunho_que_age_exige_act(self):
        assistente = self._agente()
        service.salvar_assistente(
            self.db, self.chefe, assistant_id=assistente.id, name="Agente", description=None,
            instructions="Nova.", provider_id=self.agentes.id, role_ids=[self.ti.id], source_ids=[],
        )
        self.assertEqual(
            self._status(lambda: service.publicar_assistente(self.db, self.admin, assistente.id, True)), 403
        )

    # ------------------------------------------------------------ só dá para negar

    def test_pedido_que_o_molde_so_sabe_negar_nao_aceita_aprovar(self):
        assistente = self._agente()
        pedido = self._pedido()
        pedido.pode_aprovar = False
        self.rodadas = [self._rodada(aprovacao=pedido), self._rodada("Parei.")]
        resultado = AskResult(**self._perguntar(assistente))
        self.assertFalse(resultado.pending_action.can_approve)
        conversa = resultado.conversation.id
        self.assertEqual(self._status(lambda: self._decidir(conversa, aprovar=True)), 409)
        self.assertNotIn("decidir", self._nomes())
        # A recusa não gasta a decisão: Negar continua valendo.
        self.assertIsNotNone(self._conversa(conversa).pending_action)
        self.assertEqual(self._decidir(conversa, aprovar=False)["message"]["content"], "Parei.")

    def test_acao_guardada_antes_da_atualizacao_pode_ser_aprovada(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Feito.")]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        linha = self._conversa(conversa)
        linha.pending_action = {k: v for k, v in linha.pending_action.items()
                                if k not in ("pode_aprovar", "extras", "restantes")}
        self.db.commit()
        detalhe = ConversationDetail(**service.obter_conversa(self.db, self.chefe, conversa))
        self.assertTrue(detalhe.pending_action.can_approve)
        self.assertEqual(self._decidir(conversa, aprovar=True)["message"]["content"], "Feito.")

    # ------------------------------------------------------------ o que o provedor disse

    def _erro(self):
        return ai_provider.ProviderError("pedido_recusado", mensagem="Passo criar: HTTP 400: Unknown parameter: 'x'.")

    def _mensagem_da_falha(self, acao):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            acao()
        self.assertEqual(contexto.exception.status_code, 502)
        return str(contexto.exception)

    def test_testar_conexao_mostra_o_que_o_provedor_disse(self):
        with mock.patch.object(service.provider_session, "testar_conexao", side_effect=self._erro()):
            texto = self._mensagem_da_falha(lambda: service.testar_provedor(self.db, self.chefe, self.agentes.id))
        self.assertIn("Unknown parameter: 'x'.", texto)
        self.assertIn("criar", texto)

    def test_so_o_rascunho_mostra_o_que_o_provedor_disse(self):
        assistente = self._agente()
        self.rodadas = [self._erro(), self._erro()]
        publicado = self._mensagem_da_falha(lambda: self._perguntar(assistente))
        self.assertNotIn("Unknown parameter", publicado)
        rascunho = self._mensagem_da_falha(lambda: service.enviar_pergunta(
            self.db, self.chefe, assistant_id=assistente.id, conversation_id=None, question="Oi", draft=True))
        self.assertIn("Unknown parameter: 'x'.", rascunho)

    def test_decisao_com_erro_no_chat_publicado_nao_mostra_o_provedor(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._erro()]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        self.assertNotIn("Unknown parameter", self._mensagem_da_falha(lambda: self._decidir(conversa)))

    # ------------------------------------------------------------ conversa

    def test_resposta_com_imagem_guarda_estado_ligado_a_versao(self):
        assistente = self._agente()
        self.rodadas = [self._rodada("Pronto.", imagens=[PNG]), self._rodada("De novo.")]
        resultado = AskResult(**self._perguntar(assistente))
        self.assertEqual(resultado.status, "answered")
        self.assertEqual(resultado.message.images, [PNG])
        self.assertIsNone(self._ultima("perguntar")["estado"])
        conversa = self._conversa(resultado.conversation.id)
        self.assertEqual(conversa.provider_state["guardados"], {"sessao": "sess_1"})
        self._perguntar(assistente, conversa=conversa.id, pergunta="E agora?")
        self.assertEqual(self._ultima("perguntar")["estado"], {"guardados": {"sessao": "sess_1"}})
        detalhe = ConversationDetail(**service.obter_conversa(self.db, self.chefe, conversa.id))
        self.assertEqual(detalhe.messages[1].images, [PNG])
        self.assertIsNone(detalhe.pending_action)

    def test_auditoria_diz_que_a_ia_de_sessao_sai_do_lion(self):
        assistente = self._agente()
        self.rodadas = [self._rodada("Pronto.")]
        self._perguntar(assistente)
        detalhe = [e for e in self._eventos("chat.ask") if e.outcome == "allowed"][-1].detail
        self.assertTrue(detalhe.startswith("ia=Lion (provedor de sessão); modo=sessao;"), detalhe)

    def test_versao_nova_descarta_a_sessao_antiga(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(), self._rodada()]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        service.salvar_assistente(
            self.db, self.chefe, assistant_id=assistente.id, name="Agente", description=None,
            instructions="Mudou.", provider_id=self.agentes.id, role_ids=[self.ti.id, self.agir_role.id],
            source_ids=[],
        )
        service.publicar_assistente(self.db, self.chefe, assistente.id, True)
        self._perguntar(assistente, conversa=conversa)
        self.assertIsNone(self._ultima("perguntar")["estado"])

    def test_pedido_de_aprovacao_espera_a_pessoa(self):
        assistente = self._agente()
        self.rodadas = [self._rodada("Vou clicar.", aprovacao=self._pedido())]
        resultado = AskResult(**self._perguntar(assistente))
        self.assertEqual(resultado.status, "awaiting_approval")
        self.assertEqual(resultado.pending_action.description, "Clicar em Enviar")
        self.assertEqual(resultado.message.images, [PNG])
        conversa = self._conversa(resultado.conversation.id)
        self.assertEqual(conversa.pending_action["id"], "a1")
        self.assertNotIn("imagem", conversa.pending_action)
        self.assertGreater(conversa.pending_expires_at, service._utcnow() + timedelta(minutes=9))
        detalhe = ConversationDetail(**service.obter_conversa(self.db, self.chefe, conversa.id))
        self.assertEqual(detalhe.pending_action.description, "Clicar em Enviar")
        # Outra pergunta espera a decisão.
        self.assertEqual(self._status(lambda: self._perguntar(assistente, conversa=conversa.id)), 409)

    def test_aprovar_continua_e_so_uma_vez(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Enviado.")]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        resultado = AskResult(**self._decidir(conversa, aprovar=True))
        self.assertEqual(resultado.status, "answered")
        self.assertEqual(resultado.message.content, "Enviado.")
        enviado = self._ultima("decidir")
        self.assertTrue(enviado["aprovar"])
        self.assertEqual(enviado["aprovacao"]["id"], "a1")
        self.assertEqual(enviado["api_key"], CHAVE)
        self.assertIsNone(self._conversa(conversa).pending_action)
        self.assertEqual(self._status(lambda: self._decidir(conversa)), 409)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["approved"])

    def test_negar_avisa_o_provedor(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("")]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        resultado = AskResult(**self._decidir(conversa, aprovar=False))
        self.assertFalse(self._ultima("decidir")["aprovar"])
        self.assertTrue(resultado.message.content)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["denied"])

    def test_so_quem_conversa_decide(self):
        assistente = self._agente()
        outro = self._user("outro", self.agir_role)
        self.rodadas = [self._rodada(aprovacao=self._pedido())]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        self.assertEqual(self._status(lambda: self._decidir(conversa, usuario=outro)), 404)
        self.assertIsNotNone(self._conversa(conversa).pending_action)

    def test_sem_pode_agir_o_lion_nega_sozinho(self):
        # Provedor marcado como "não age", mas o molde pede aprovação.
        service.salvar_provedor(
            self.db, self.chefe, provider_id=self.agentes.id, name="Agentes", model="computer-use-1", api_key=None,
            base_url="https://api.openai.com/v1", template=provider_template.molde_pronto("openai_agents"),
            acts=False,
        )
        assistente = self._agente(can_act=False)
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Não fiz.")]
        resultado = AskResult(**self._perguntar(assistente))
        self.assertEqual(resultado.status, "answered")
        self.assertFalse(self._ultima("decidir")["aprovar"])
        self.assertIsNone(self._conversa(resultado.conversation.id).pending_action)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["denied_auto"])

    def test_negacoes_automaticas_tem_limite(self):
        service.salvar_provedor(
            self.db, self.chefe, provider_id=self.agentes.id, name="Agentes", model="computer-use-1", api_key=None,
            base_url="https://api.openai.com/v1", template=provider_template.molde_pronto("openai_agents"),
            acts=False,
        )
        assistente = self._agente(can_act=False)
        self.rodadas = [self._rodada(aprovacao=self._pedido(str(i))) for i in range(20)]
        self.assertEqual(self._status(lambda: self._perguntar(assistente)), 502)
        self.assertIn("encerrar", self._nomes())
        self.assertLessEqual(self._nomes().count("decidir"), service.MAX_NEGACOES_AUTOMATICAS)

    def test_pode_agir_desligado_durante_a_espera_vira_negar(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Ok.")]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        service.salvar_assistente(
            self.db, self.chefe, assistant_id=assistente.id, name="Agente", description=None, instructions="x",
            provider_id=self.provedor.id, role_ids=[self.ti.id, self.agir_role.id], source_ids=[], can_act=False,
        )
        service.publicar_assistente(self.db, self.chefe, assistente.id, True)
        self._decidir(conversa, aprovar=True)
        # A versão mudou: a sessão antiga é cancelada, nada é aprovado.
        self.assertNotIn("decidir", self._nomes())
        self.assertIn("cancelar", self._nomes())
        self.assertIsNone(self._conversa(conversa).pending_action)
        self.assertIsNone(self._conversa(conversa).provider_state)

    def test_aprovacao_vencida_e_cancelada(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido())]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        linha = self._conversa(conversa)
        linha.pending_expires_at = service._utcnow() - timedelta(seconds=1)
        self.db.commit()
        self.assertEqual(self._status(lambda: self._decidir(conversa)), 409)
        self.assertEqual(service.vencer_aprovacoes(self.db), 1)
        self.assertEqual(self._ultima("cancelar")["aprovacao"]["id"], "a1")
        linha = self._conversa(conversa)
        self.assertIsNone(linha.pending_action)
        self.assertIsNone(linha.provider_state)
        ultima = self.db.query(BaboonMessage).filter(BaboonMessage.conversation_id == conversa).order_by(
            BaboonMessage.id.desc()).first()
        self.assertIn("venceu", ultima.content)
        self.assertEqual([e.outcome for e in self._eventos("chat.action")], ["expired"])
        self.assertEqual(service.vencer_aprovacoes(self.db), 0)

    def test_erro_do_provedor_limpa_a_sessao(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(), ai_provider.ProviderError("limite_provedor")]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        self.assertEqual(self._status(lambda: self._perguntar(assistente, conversa=conversa)), 502)
        self.assertIsNone(self._conversa(conversa).provider_state)

    def test_auditoria_nunca_guarda_chave_nem_imagem(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Ok.", imagens=[PNG])]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        self._decidir(conversa)
        for evento in self.db.query(BaboonAssistantAuditEvent).all():
            texto = f"{evento.event} {evento.outcome} {evento.detail}"
            self.assertNotIn(CHAVE, texto)
            self.assertNotIn("data:image", texto)

    def test_testar_rascunho_tambem_pede_aprovacao(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada("Ok.")]
        resultado = service.enviar_pergunta(
            self.db, self.chefe, assistant_id=assistente.id, conversation_id=None, question="Teste", draft=True
        )
        self.assertEqual(resultado["status"], "awaiting_approval")
        self._decidir(resultado["conversation"]["id"])
        self.assertTrue(self._ultima("decidir")["aprovar"])

    def test_rota_de_conversa_e_rota_de_rascunho_nao_se_misturam(self):
        assistente = self._agente()
        self.rodadas = [self._rodada(aprovacao=self._pedido()), self._rodada(aprovacao=self._pedido("a2"))]
        rascunho = service.enviar_pergunta(
            self.db, self.chefe, assistant_id=assistente.id, conversation_id=None, question="Teste", draft=True
        )["conversation"]["id"]
        normal = self._perguntar(assistente)["conversation"]["id"]
        decidir = service.decidir_acao
        self.assertEqual(self._status(lambda: decidir(self.db, self.chefe, rascunho, approve=True, draft=False)), 404)
        self.assertEqual(self._status(lambda: decidir(self.db, self.chefe, normal, approve=True, draft=True)), 404)
        self.assertIsNotNone(self._conversa(rascunho).pending_action)
        self.assertIsNotNone(self._conversa(normal).pending_action)

    # ------------------------------------------------------------ funções "age" das Fontes

    def _fonte_que_age(self, acting=("apagar",)):
        fonte = service.salvar_fonte(
            self.db, self.chefe, source_id=self.fonte.id, name="Pasta RH", description=None,
            config={"pasta": "x"}, vault_credential_id=None, acting_tools=list(acting),
        )
        return fonte

    def test_marcar_funcoes_que_agem(self):
        fonte = self._fonte_que_age(["apagar", "apagar", "mover"])
        self.assertEqual(self.db.get(BaboonSource, fonte.id).acting_tools, ["apagar", "mover"])
        self.assertEqual(service.serializar_fonte(self.db, fonte)["acting_tools"], ["apagar", "mover"])
        self.assertEqual(
            self._status(lambda: self._fonte_que_age(["nome com espaço"])), 422
        )

    def test_sessao_pede_aprovacao_para_funcao_que_age(self):
        self._fonte_que_age(["buscar"])
        assistente = self._agente(source_ids=[self.fonte.id])
        self.rodadas = [self._rodada()]
        self._perguntar(assistente)
        precisa = self._ultima("perguntar")["precisa_aprovar"]
        nome = self._ultima("perguntar")["tools"][0].name
        self.assertTrue(precisa(nome))

    def test_marcar_depois_de_publicar_ja_vale(self):
        assistente = self._agente(source_ids=[self.fonte.id])
        self._fonte_que_age(["buscar"])
        self.rodadas = [self._rodada()]
        self._perguntar(assistente)
        precisa = self._ultima("perguntar")["precisa_aprovar"]
        self.assertTrue(precisa(self._ultima("perguntar")["tools"][0].name))

    def _rodar_funcao(self, **kwargs):
        kwargs["executar"](kwargs["tools"][0].name, "abrir chamado")
        return self._rodada("Feito.")

    def test_funcao_que_age_avisa_o_executor(self):
        self._fonte_que_age(["buscar"])
        assistente = self._agente(source_ids=[self.fonte.id])
        recebidos = []

        def ferramenta(*args, **kwargs):
            recebidos.append(kwargs.get("age"))
            return service.sources.ToolOutput(resultados=[], texto="ok")

        self.rodadas = [self._rodar_funcao]
        with mock.patch.object(service.sources, "executar_ferramenta", ferramenta):
            self._perguntar(assistente)
        self.assertEqual(recebidos, [True])

    def test_funcao_que_so_le_nao_avisa_que_age(self):
        assistente = self._agente(source_ids=[self.fonte.id])
        recebidos = []

        def ferramenta(*args, **kwargs):
            recebidos.append(kwargs.get("age"))
            return service.sources.ToolOutput(resultados=[], texto="ok")

        self.rodadas = [self._rodar_funcao]
        with mock.patch.object(service.sources, "executar_ferramenta", ferramenta):
            self._perguntar(assistente)
        self.assertEqual(recebidos, [False])

    def test_acao_incerta_para_a_pergunta_com_aviso_claro(self):
        self._fonte_que_age(["buscar"])
        assistente = self._agente(source_ids=[self.fonte.id])

        def ferramenta(*args, **kwargs):
            raise service.sources.SourceError("acao_incerta")

        self.rodadas = [self._rodar_funcao]
        with mock.patch.object(service.sources, "executar_ferramenta", ferramenta):
            with self.assertRaises(service.AssistantServiceError) as erro:
                self._perguntar(assistente)
        self.assertEqual(erro.exception.status_code, 502)
        self.assertIn("não sei se a ação foi feita", erro.exception.message)
        self.assertIn("Confira no sistema", erro.exception.message)
        # Só uma chamada ao provedor: nada foi repetido.
        self.assertEqual(self._nomes().count("perguntar"), 1)

    def test_acao_incerta_depois_de_aprovar_tambem_para_com_aviso(self):
        self._fonte_que_age(["buscar"])
        assistente = self._agente(source_ids=[self.fonte.id])
        pedido = provider_session.Aprovacao(tipo="fonte", id="f1", descricao="Usar a função", nome="x", argumentos="y")

        def ferramenta(*args, **kwargs):
            raise service.sources.SourceError("acao_incerta")

        self.rodadas = [self._rodada(aprovacao=pedido), self._rodar_funcao]
        conversa = self._perguntar(assistente)["conversation"]["id"]
        with mock.patch.object(service.sources, "executar_ferramenta", ferramenta):
            with self.assertRaises(service.AssistantServiceError) as erro:
                self._decidir(conversa)
        self.assertIn("não sei se a ação foi feita", erro.exception.message)
        self.assertIsNone(self._conversa(conversa).pending_action)

    def test_modo_classico_nunca_roda_funcao_que_age(self):
        self._fonte_que_age(["buscar"])
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        resultado = service.enviar_pergunta(
            self.db, self.ana, assistant_id=self.assistente.id, conversation_id=None, question="Férias?"
        )
        self.assertEqual(resultado["status"], "answered")
        # fake_responder chamou a 1ª ferramenta: ela não rodou.
        self.assertEqual(self.buscas, [])


if __name__ == "__main__":
    unittest.main()
