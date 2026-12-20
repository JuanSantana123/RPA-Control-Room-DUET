"""Agentes, etapa E2: perfil do agente.

- Ícone e responsável: dados do agente, fora das versões.
- Perguntas prontas: entram na versão; quem conversa vê só as publicadas.
- Memória da conversa: nenhuma, últimos turnos ou resumo. O resumo é
  feito pela IA, guardado na conversa e só cresce com o que é novo; se
  falhar, valem os últimos turnos.
- Modelo reserva: só quando o provedor está sem tempo, no limite ou fora
  do ar; nunca em outro erro.
- Agentes afetados por uma mudança de limites em Configurações.
- Arquivos do chat: ficam no pedido, ou entram numa base escolhida para
  quem pode contribuir nela.

Tudo com banco SQLite em memória, pasta temporária e valores falsos.
"""

from unittest import mock

import test_baboon_agents_e2 as e2
import test_baboon_chat_attachments as ca

from baboon import ai_provider
from baboon import assistants_service as service
from models import (
    BaboonAssistantAuditEvent,
    BaboonChatAttachment,
    BaboonConversation,
    BaboonKnowledgeBase,
)
from schemas.baboon_assistants import AssistantPublicItem


class IconeEResponsavelTests(e2._Base):
    def test_icone_valido_vazio_e_mantido(self):
        self.assertEqual(self._editar(icon="calendar").icon, "calendar")
        self.assertEqual(self._editar().icon, "calendar")
        self.assertIsNone(self._editar(icon="  ").icon)
        for ruim in ("Calendário", "a b", "x" * 41, "<svg>", 3):
            with self.subTest(icone=ruim):
                self.assertEqual(self._status(lambda: self._editar(icon=ruim)), 422)

    def test_responsavel_nasce_quem_cria_e_pode_mudar(self):
        novo = self._criar(self.carla, "Do criador")
        self.assertEqual(novo.owner_user_id, self.carla.id)
        self.assertEqual(self._editar(owner_user_id=self.ana.id).owner_user_id, self.ana.id)
        self.assertEqual(self._editar().owner_user_id, self.ana.id)
        item = self._admin_item(self.admin, self.assistente)
        self.assertEqual(item["icon"], None)
        self.assertEqual(item["owner_user_id"], self.ana.id)
        self.assertEqual(item["owner_name"], self.ana.name or self.ana.username)

    def test_responsavel_inexistente_ou_inativo_e_recusado(self):
        self.assertEqual(self._status(lambda: self._editar(owner_user_id=99999)), 422)
        self.bruno.is_active = False
        self.db.commit()
        self.assertEqual(self._status(lambda: self._editar(owner_user_id=self.bruno.id)), 422)

    def test_icone_e_responsavel_nao_mudam_a_versao(self):
        self._editar()
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self._editar(icon="calendar", owner_user_id=self.ana.id)
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])


class PerguntasProntasTests(e2._Base):
    def test_limpa_espacos_vazias_e_repetidas(self):
        salvo = self._editar(starter_prompts=["  Quantos dias de férias? ", "", "Quantos dias de férias?", "VR"])
        self.assertEqual(salvo.starter_prompts, ["Quantos dias de férias?", "VR"])
        self.assertEqual(self._editar().starter_prompts, ["Quantos dias de férias?", "VR"])
        self.assertEqual(self._editar(starter_prompts=[]).starter_prompts, [])

    def test_limites(self):
        for ruim in ([f"p{n}" for n in range(11)], ["x" * 201], "texto", [3]):
            with self.subTest(valor=ruim):
                self.assertEqual(self._status(lambda: self._editar(starter_prompts=ruim)), 422)

    def test_quem_conversa_ve_so_as_publicadas(self):
        self._editar(starter_prompts=["Primeira"])
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self._editar(starter_prompts=["Rascunho"])
        publico = service.serializar_assistente_publico(self.db, self.assistente)
        self.assertEqual(publico["starter_prompts"], ["Primeira"])
        self.assertTrue(self._admin_item(self.admin, self.assistente)["draft_changed"])

    def test_quem_conversa_ve_so_os_tipos_de_ferramenta(self):
        tipos = service.serializar_assistente_publico(self.db, self.assistente)["tool_kinds"]
        self.assertEqual(tipos, ["source"])
        config = service._Config(
            instructions="", max_tool_calls=None, answer_deadline_seconds=None, can_act=False,
            provider=None, sources=[], knowledge_base_ids=[1],
            mcp_servers=[{"server_id": 9, "tools": ["apagar"], "policies": {}}, {"server_id": 8, "tools": []}],
        )
        self.assertEqual(service._tipos_de_ferramenta(config), ["knowledge", "mcp"])
        config.mcp_servers = [{"server_id": 8, "tools": []}]
        self.assertEqual(service._tipos_de_ferramenta(config), ["knowledge"])

    def test_quem_conversa_ve_o_nome_da_fonte_publicada(self):
        publico = service.serializar_assistente_publico(self.db, self.assistente, usuario=self.ana)
        fonte = service._fontes_da_config(self.db, service._config_publicada(self.db, self.assistente))[0][0]
        self.assertEqual(
            publico["tool_groups"],
            [{"kind": "source", "name": None, "icon": None, "items": [fonte.name]}],
        )
        AssistantPublicItem(**publico)

    def test_base_que_a_pessoa_nao_le_nao_aparece(self):
        config = service._Config(
            instructions="", max_tool_calls=None, answer_deadline_seconds=None, can_act=False,
            provider=None, sources=[], knowledge_base_ids=[1, 2],
        )
        self.db.add_all([
            BaboonKnowledgeBase(id=1, name="Normas"), BaboonKnowledgeBase(id=2, name="Sigilosa"),
        ])
        self.db.commit()
        with mock.patch.object(service, "_bases_que_le", return_value=[1]):
            grupos = service._grupos_de_ferramentas(self.db, self.ana, config)
        self.assertEqual(grupos, [{"kind": "knowledge", "name": None, "icon": None, "items": ["Normas"]}])
        # Sem saber quem é a pessoa, nenhum nome de base sai.
        self.assertEqual(service._grupos_de_ferramentas(self.db, None, config), [])

    def test_versao_antiga_sem_os_campos_novos_nao_fica_alterada(self):
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])
        self.assertEqual(service.serializar_assistente_publico(self.db, self.assistente)["starter_prompts"], [])


class _Conversa(e2._Base):
    def _conversar(self, vezes, **campos):
        if campos:
            self._editar(**campos)
            service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        conversa = None
        for numero in range(vezes):
            resposta = self._perguntar(self.ana, conversa, pergunta=f"Pergunta {numero}")
            conversa = resposta["conversation"]["id"]
        return conversa


class MemoriaTests(_Conversa):
    def test_validacao(self):
        for campos in ({"memory_mode": "tudo"}, {"memory_turns": 0}, {"memory_turns": 51}, {"memory_turns": "3"}):
            with self.subTest(campos=campos):
                self.assertEqual(self._status(lambda: self._editar(**campos)), 422)

    def test_padrao_continua_com_as_ultimas_10_mensagens(self):
        conversa = self._conversar(7)
        self._perguntar(self.ana, conversa, pergunta="Agora")
        self.assertEqual(len(self.respostas[-1]["history"]), 10)

    def test_nenhuma_nao_manda_historico(self):
        conversa = self._conversar(2, memory_mode="none")
        self._perguntar(self.ana, conversa, pergunta="Agora")
        self.assertEqual(self.respostas[-1]["history"], [])

    def test_ultimos_turnos_escolhidos(self):
        conversa = self._conversar(3, memory_mode="turns", memory_turns=1)
        self._perguntar(self.ana, conversa, pergunta="Agora")
        historico = self.respostas[-1]["history"]
        self.assertEqual([papel for papel, _ in historico], ["user", "assistant"])
        self.assertEqual(historico[0][1], "Pergunta 2")


class ResumoTests(_Conversa):
    def test_resume_o_que_ficou_para_tras_e_guarda_na_conversa(self):
        conversa = self._conversar(4, memory_mode="summary", memory_turns=1)
        # 3ª pergunta: a 1ª troca sai da janela de 1 turno; na 4ª, a 2ª.
        pedidos_de_resumo = [r for r in self.respostas if r["instructions"] == service.INSTRUCOES_DO_RESUMO]
        self.assertEqual(len(pedidos_de_resumo), 2)
        self.assertEqual(pedidos_de_resumo[0]["tools"], [])
        self.assertIn("Pergunta 0", pedidos_de_resumo[0]["question"])
        # Só o que é novo vai no segundo resumo, junto do resumo anterior.
        self.assertNotIn("Pergunta 0", pedidos_de_resumo[1]["question"])
        self.assertIn("São 30 dias de férias.", pedidos_de_resumo[1]["question"])
        self.assertIn("Pergunta 1", pedidos_de_resumo[1]["question"])
        linha = self.db.get(BaboonConversation, conversa)
        self.db.refresh(linha)
        self.assertEqual(linha.memory_summary, "São 30 dias de férias.")
        self.assertIsNotNone(linha.memory_summary_until)
        final = self.respostas[-1]
        self.assertEqual(final["history"][0][0], "user")
        self.assertIn("São 30 dias de férias.", final["history"][0][1])
        self.assertIn("Pergunta 2", final["history"][0][1])

    def test_resumo_que_falha_usa_os_ultimos_turnos(self):
        conversa = self._conversar(2, memory_mode="summary", memory_turns=1)
        original = service.ai_provider.responder

        def falha_no_resumo(**kwargs):
            if kwargs["instructions"] == service.INSTRUCOES_DO_RESUMO:
                raise ai_provider.ProviderError("limite_provedor")
            return original(**kwargs)

        with mock.patch.object(service.ai_provider, "responder", falha_no_resumo):
            resposta = self._perguntar(self.ana, conversa, pergunta="Agora")
        self.assertEqual(resposta["status"], "answered")
        historico = self.respostas[-1]["history"]
        self.assertEqual(historico[0][1], "Pergunta 1")


class ModeloReservaTests(_Conversa):
    def _falha_no_principal(self, codigo):
        original = service.ai_provider.responder

        def responder(**kwargs):
            if kwargs["model"] == "claude-opus-5-5":
                self.respostas.append(kwargs)
                raise ai_provider.ProviderError(codigo)
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder)

    def _com_reserva(self, reserva="claude-sonnet-5-5"):
        self._editar(fallback_model=reserva)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def test_validacao_e_versao(self):
        self.assertEqual(self._status(lambda: self._editar(fallback_model="x" * 81)), 422)
        self.assertIsNone(self._editar(fallback_model=" ").fallback_model)
        self._com_reserva()
        self.assertEqual(self.assistente.fallback_model, "claude-sonnet-5-5")

    def test_usa_a_reserva_quando_o_provedor_esta_no_limite_sem_tempo_ou_fora(self):
        self._com_reserva()
        for codigo in ("limite_provedor", "tempo_ia", "provedor_indisponivel"):
            with self.subTest(codigo=codigo), self._falha_no_principal(codigo):
                self.respostas.clear()
                resposta = self._perguntar(self.ana)
                self.assertEqual(resposta["status"], "answered")
                self.assertEqual([r["model"] for r in self.respostas], ["claude-opus-5-5", "claude-sonnet-5-5"])
        eventos = self.db.query(BaboonAssistantAuditEvent).filter_by(event="chat.fallback").all()
        self.assertEqual(len(eventos), 3)
        self.assertIn("limite_provedor", eventos[0].detail)

    def test_outro_erro_nao_usa_a_reserva(self):
        self._com_reserva()
        with self._falha_no_principal("chave_invalida"):
            self.respostas.clear()
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
        self.assertEqual(len(self.respostas), 1)

    def test_sem_reserva_ou_reserva_igual_ao_principal(self):
        for reserva in (None, "claude-opus-5-5"):
            with self.subTest(reserva=reserva):
                self._com_reserva(reserva)
                with self._falha_no_principal("limite_provedor"):
                    self.respostas.clear()
                    self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
                self.assertEqual(len(self.respostas), 1)


class AgentesAfetadosTests(e2._Base):
    def test_lista_quem_passa_do_teto_novo_e_quem_usa_o_padrao(self):
        self._editar(max_tool_calls=8)
        outro = self._criar(self.admin, "Sem exceção")
        atuais = service.obter_configuracoes(self.db)
        afetados = service.agentes_afetados(self.db, {**atuais, "ceiling_tool_calls": 5})
        self.assertEqual([a["id"] for a in afetados], [self.assistente.id])
        self.assertIn("consultas", afetados[0]["reasons"][0].lower())
        afetados = service.agentes_afetados(self.db, {**atuais, "answer_deadline_seconds": atuais["answer_deadline_seconds"] + 10})
        self.assertEqual(sorted(a["id"] for a in afetados), sorted([self.assistente.id, outro.id]))
        self.assertEqual(service.agentes_afetados(self.db, atuais), [])


class ArquivosDoChatTests(ca._ComAnexos):
    def _editar(self, usuario=None, **campos):
        dados = {
            "name": self.assistente.name, "description": "Dúvidas de RH", "instructions": "Responda curto.",
            "provider_id": self.provedor.id, "role_ids": [self.rh.id], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        return service.salvar_assistente(self.db, usuario or self.admin, assistant_id=self.assistente.id, **dados)

    def test_modo_base_exige_a_base_e_contribuir(self):
        normas = self._base(papeis=[(self.rh.id, "contribuir")])
        self.assertEqual(self._status(lambda: self._editar(chat_files_mode="base")), 422)
        self.assertEqual(self._status(lambda: self._editar(chat_files_mode="outro")), 422)
        salvo = self._editar(chat_files_mode="base", chat_files_base_id=normas.id)
        self.assertEqual((salvo.chat_files_mode, salvo.chat_files_base_id), ("base", normas.id))
        self.assertIsNone(self._editar(chat_files_mode="request").chat_files_base_id)
        # Quem cria agentes, sem "contribuir" na base, não escolhe a base.
        self.assertEqual(
            self._status(lambda: service.salvar_assistente(
                self.db, self.carla, assistant_id=None, name="Do criador", description=None, instructions="",
                provider_id=self.provedor.id, role_ids=[], source_ids=[self.fonte.id],
                chat_files_mode="base", chat_files_base_id=normas.id,
            )),
            403,
        )

    def _publicar_em_base(self, nivel_de_ana):
        normas = self._base(papeis=[(self.rh.id, nivel_de_ana)])
        self._editar(chat_files_mode="base", chat_files_base_id=normas.id)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        return normas

    def test_quem_contribui_tem_o_anexo_incorporado(self):
        self._publicar_em_base("contribuir")
        anexo = self._anexar()
        resposta = self._perguntar(ids=[anexo.id])
        self.db.expire_all()
        self.assertIsNotNone(self.db.get(BaboonChatAttachment, anexo.id).knowledge_document_id)
        self.assertTrue(any("Normas RH" in aviso for aviso in resposta["message"]["notices"]))

    def test_quem_so_le_a_base_fica_com_o_anexo_so_no_pedido(self):
        self._publicar_em_base("ler")
        anexo = self._anexar()
        resposta = self._perguntar(ids=[anexo.id])
        self.db.expire_all()
        self.assertIsNone(self.db.get(BaboonChatAttachment, anexo.id).knowledge_document_id)
        self.assertTrue(any("só neste pedido" in aviso for aviso in resposta["message"]["notices"]))



class CamposOmitidosNaApiTests(e2._Base):
    def test_campos_do_perfil_que_nao_vem_ficam_como_estao(self):
        from api.baboon_assistants import _dados_do_agente
        from schemas.baboon_assistants import AssistantSave

        base = {"name": "RH", "provider_id": self.provedor.id, "role_ids": [self.rh.id]}
        dados = _dados_do_agente(AssistantSave(**base))
        for campo in (
            "icon", "owner_user_id", "starter_prompts", "memory_mode", "memory_turns",
            "fallback_model", "chat_files_mode", "chat_files_base_id",
        ):
            self.assertNotIn(campo, dados)
        dados = _dados_do_agente(AssistantSave(**base, icon=None, starter_prompts=[]))
        self.assertEqual((dados["icon"], dados["starter_prompts"]), (None, []))
