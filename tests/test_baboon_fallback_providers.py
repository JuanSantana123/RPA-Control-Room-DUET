"""Agentes: provedores reserva.

Se o provedor principal está no limite, sem crédito, sem tempo ou fora
do ar, o Lion tenta os provedores reserva do agente, na ordem escolhida
e no tempo que sobrar. Erro de configuração do principal nunca troca.

Tudo com banco SQLite em memória, pasta temporária e valores falsos.
"""

import copy
import unittest
from unittest import mock

import test_baboon_agent_profile as perfil
from test_baboon_embeddings import molde_embeddings

from baboon import ai_provider
from baboon import assistants_service as service
from baboon import provider_template as moldes
from models import BaboonAssistantAuditEvent, BaboonAssistantRelease


class _Reservas(perfil._Conversa):
    def setUp(self):
        super().setUp()
        self.openai = self._provedor("OpenAI", "gpt-5")
        self.gemini = self._provedor("Gemini", "gemini-3")
        self.falhas = {}
        self.tentados = []

    def _provedor(self, nome, modelo, **campos):
        dados = dict(
            name=nome, kind=None, model=modelo, base_url=f"https://{nome.lower()}.exemplo.test/v1",
            template=copy.deepcopy(moldes.molde_pronto("openai")), api_key="chave-falsa-1234",
        )
        dados.update(campos)
        return service.salvar_provedor(self.db, self.admin, provider_id=None, **dados)

    def _salvar(self, *reservas, publicar=True, **campos):
        self._editar(
            fallback_providers=[r if isinstance(r, dict) else {"provider_id": r.id, "model": None} for r in reservas],
            **campos,
        )
        if publicar:
            service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def _com_falhas(self, **por_modelo):
        """Cada modelo falha com o código dado; os outros respondem."""

        original = service.ai_provider.responder
        self.tentados = []
        codigos = {nome.replace("_", "-"): codigo for nome, codigo in por_modelo.items()}

        def responder(**kwargs):
            self.tentados.append(kwargs["model"])
            if kwargs["model"] in codigos:
                raise ai_provider.ProviderError(codigos[kwargs["model"]])
            return original(**kwargs)

        return mock.patch.object(service.ai_provider, "responder", responder)


class SalvarTests(_Reservas):
    def test_guarda_na_ordem_e_devolve_no_agente(self):
        self._salvar({"provider_id": self.gemini.id, "model": " gemini-mini "}, self.openai)
        esperado = [
            {"provider_id": self.gemini.id, "model": "gemini-mini"},
            {"provider_id": self.openai.id, "model": None},
        ]
        self.assertEqual(self._admin_item(self.admin, self.assistente)["fallback_providers"], esperado)
        self._editar()
        self.assertEqual(self._admin_item(self.admin, self.assistente)["fallback_providers"], esperado)
        self._salvar(publicar=False)
        self.assertEqual(self._admin_item(self.admin, self.assistente)["fallback_providers"], [])

    def test_recusa_escolha_que_nao_funciona(self):
        agente = self._provedor("Age", "x", acts=True)
        vetores = self._provedor(
            "Vetores", "emb", purpose="embeddings", template=self._molde_de_vetores(),
        )
        casos = {
            "igual ao principal": [self.provedor.id],
            "repetido": [self.openai.id, self.openai.id],
            "inexistente": [99999],
            "age em sistemas": [agente.id],
            "não é de conversa": [vetores.id],
            "demais": [self.openai.id] * 6,
        }
        for nome, ids in casos.items():
            with self.subTest(caso=nome):
                lista = [{"provider_id": i, "model": None} for i in ids]
                self.assertIn(
                    self._status(lambda lista=lista: self._editar(fallback_providers=lista)), (404, 422),
                )
        self.assertEqual(
            self._status(lambda: self._editar(
                fallback_providers=[{"provider_id": self.openai.id, "model": "x" * 81}],
            )), 422,
        )

    @staticmethod
    def _molde_de_vetores():
        return molde_embeddings()

    def test_principal_em_sessao_nao_aceita_reserva(self):
        with mock.patch.object(service.provider_template, "e_sessao", lambda molde: True):
            self.assertEqual(
                self._status(lambda: self._editar(
                    fallback_providers=[{"provider_id": self.openai.id, "model": None}],
                )), 422,
            )

    def test_principal_trocado_para_um_que_ja_e_reserva(self):
        self._salvar(self.openai)
        self.assertEqual(self._status(lambda: self._editar(provider_id=self.openai.id)), 422)

    def test_entra_na_versao_e_versao_antiga_continua_igual(self):
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        antiga = copy.deepcopy(versao.snapshot)
        antiga.pop("fallback_providers", None)
        versao.snapshot = antiga
        self.db.commit()
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])
        self._salvar(self.openai, publicar=False)
        self.assertTrue(self._admin_item(self.admin, self.assistente)["draft_changed"])
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])
        copia = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id).snapshot
        self.assertEqual(copia["fallback_providers"][0]["provider"]["id"], self.openai.id)
        self.assertNotIn("chave-falsa", str(copia))

    def test_duplicar_leva_as_reservas_e_o_modelo_reserva(self):
        self._salvar(self.openai, fallback_model="claude-sonnet-5-5")
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(self._admin_item(self.admin, copia)["fallback_providers"],
                         [{"provider_id": self.openai.id, "model": None}])
        self.assertEqual(copia.fallback_model, "claude-sonnet-5-5")

    def test_api_mantem_o_que_nao_vem_e_o_contrato_tem_o_campo(self):
        from api.baboon_assistants import _dados_do_agente
        from schemas.baboon_assistants import AssistantAdminItem, AssistantSave

        base = {"name": "RH", "provider_id": self.provedor.id, "role_ids": []}
        self.assertNotIn("fallback_providers", _dados_do_agente(AssistantSave(**base)))
        dados = _dados_do_agente(AssistantSave(**base, fallback_providers=[{"provider_id": 7}]))
        self.assertEqual(dados["fallback_providers"], [{"provider_id": 7, "model": None}])
        self.assertIn("fallback_providers", AssistantAdminItem.model_fields)


class ProvedorEmUsoComoReservaTests(_Reservas):
    def test_excluir_recusa_se_esta_na_versao_no_ar(self):
        self._salvar(self.openai)
        self.assertEqual(
            self._status(lambda: service.excluir_provedor(self.db, self.admin, self.openai.id)), 409)

    def test_excluir_tira_do_rascunho(self):
        self._salvar(self.openai, self.gemini, publicar=False)
        service.excluir_provedor(self.db, self.admin, self.openai.id)
        self.db.refresh(self.assistente)
        self.assertEqual([i["provider_id"] for i in self.assistente.fallback_providers], [self.gemini.id])

    def test_reserva_em_uso_nao_vira_provedor_que_age_nem_muda_de_uso(self):
        self._salvar(self.openai, publicar=False)
        comum = dict(
            provider_id=self.openai.id, name="OpenAI", kind=None, model="gpt-5",
            base_url=self.openai.base_url, api_key=None,
        )
        self.assertEqual(
            self._status(lambda: service.salvar_provedor(
                self.db, self.admin, template=self.openai.template, acts=True, **comum)), 409)
        self.assertEqual(
            self._status(lambda: service.salvar_provedor(
                self.db, self.admin, template=SalvarTests._molde_de_vetores(), purpose="embeddings", **comum)), 409)


class CadeiaTests(_Reservas):
    def test_usa_os_provedores_na_ordem(self):
        self._salvar(self.openai, {"provider_id": self.gemini.id, "model": "gemini-mini"})
        for codigo in ("limite_provedor", "provedor_indisponivel", "tempo_ia", "sem_conexao", "sem_conexao_maquina"):
            with self.subTest(codigo=codigo), self._com_falhas(claude_opus_5_5=codigo, gpt_5="limite_provedor"):
                self.respostas.clear()
                resposta = self._perguntar(self.ana)
                self.assertEqual(resposta["status"], "answered")
                self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5", "gemini-mini"])
        enviado = self.respostas[-1]
        self.assertEqual(enviado["base_url"], self.gemini.base_url)
        self.assertEqual(enviado["api_key"], "chave-falsa-1234")
        self.assertEqual(enviado["template"], self.gemini.template)

    def test_primeiro_o_modelo_reserva_do_mesmo_provedor(self):
        self._salvar(self.openai, fallback_model="claude-sonnet-5-5")
        with self._com_falhas(claude_opus_5_5="limite_provedor", claude_sonnet_5_5="limite_provedor"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "claude-sonnet-5-5", "gpt-5"])

    def test_erro_de_configuracao_do_principal_nao_troca(self):
        self._salvar(self.openai)
        for codigo in ("chave_invalida", "sem_permissao", "modelo_inexistente", "pedido_recusado",
                       "resposta_vazia", "acao_incerta", "maquinas_ia_ocupadas"):
            with self.subTest(codigo=codigo), self._com_falhas(claude_opus_5_5=codigo):
                self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
                self.assertEqual(self.tentados, ["claude-opus-5-5"])

    def test_reserva_mal_configurada_passa_para_a_proxima(self):
        self._salvar(self.openai, self.gemini)
        with self._com_falhas(claude_opus_5_5="limite_provedor", gpt_5="chave_invalida"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5", "gemini-3"])

    def test_acao_incerta_na_reserva_para_a_cadeia(self):
        self._salvar(self.openai, self.gemini)
        with self._com_falhas(claude_opus_5_5="limite_provedor", gpt_5="acao_incerta"):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5"])

    def test_reserva_que_nao_abre_e_pulada(self):
        self._salvar(self.openai, self.gemini)
        self.openai.api_key_encrypted = "estragada"
        self.db.commit()
        with self._com_falhas(claude_opus_5_5="limite_provedor"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gemini-3"])
        pulado = self.db.query(BaboonAssistantAuditEvent).filter_by(event="chat.fallback_skipped").one()
        self.assertEqual(pulado.detail, "provedor=OpenAI")

    def test_reserva_que_passou_a_agir_e_pulada(self):
        self._salvar(self.openai, self.gemini)
        self.openai.acts = True
        self.db.commit()
        with self._com_falhas(claude_opus_5_5="limite_provedor"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gemini-3"])

    def test_todas_falham_mostra_o_erro_do_principal(self):
        self._salvar(self.openai)
        with self._com_falhas(claude_opus_5_5="limite_provedor", gpt_5="chave_invalida"):
            with self.assertRaises(service.AssistantServiceError) as caso:
                self._perguntar(self.ana)
            with self.assertRaises(service.AssistantServiceError) as teste:
                service.enviar_pergunta(
                    self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                    question="a", draft=True,
                )
        self.assertEqual(caso.exception.status_code, 502)
        self.assertIn("limitando as chamadas", str(caso.exception))
        self.assertNotIn("OpenAI", str(caso.exception))
        # Quem configura vê também o que houve com a reserva.
        self.assertIn("limitando as chamadas", str(teste.exception))
        self.assertIn('"OpenAI"', str(teste.exception))
        erro = self.db.query(BaboonAssistantAuditEvent).filter_by(event="chat.ask", outcome="error").first()
        self.assertIn("reservas=OpenAI: chave_invalida", erro.detail)

    def test_sem_tempo_nao_tenta(self):
        self._salvar(self.openai)
        with self._com_falhas(claude_opus_5_5="tempo_ia"), mock.patch.object(
            service, "MIN_SEGUNDOS_DA_RESERVA", 10_000,
        ):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
        self.assertEqual(self.tentados, ["claude-opus-5-5"])

    def test_mostra_quem_respondeu(self):
        self._salvar(self.openai)
        with self._com_falhas(claude_opus_5_5="limite_provedor"):
            resposta = self._perguntar(self.ana)
            teste = service.enviar_pergunta(
                self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                question="a", draft=True,
            )
        avisos = " ".join(resposta["message"]["notices"])
        self.assertIn("provedor reserva", avisos)
        # Quem só conversa não vê o nome; quem configura vê.
        self.assertNotIn("OpenAI", avisos)
        self.assertIn("OpenAI", " ".join(teste["message"]["notices"]))
        troca = self.db.query(BaboonAssistantAuditEvent).filter_by(event="chat.fallback").first()
        self.assertIn("motivo=limite_provedor", troca.detail)
        self.assertIn("OpenAI", troca.detail)
        pergunta = self.db.query(BaboonAssistantAuditEvent).filter_by(event="chat.ask", outcome="allowed").first()
        self.assertIn("provedor_reserva=OpenAI", pergunta.detail)

    def test_sem_falha_nada_muda(self):
        self._salvar(self.openai)
        with self._com_falhas():
            resposta = self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5"])
        self.assertNotIn("reserva", " ".join(resposta["message"]["notices"]))

    def test_resumo_que_falhou_por_limite_vai_direto_para_a_reserva(self):
        conversa = self._conversar(3, memory_mode="summary", memory_turns=1)
        self._salvar(self.openai, memory_mode="summary", memory_turns=1)
        with self._com_falhas(claude_opus_5_5="limite_provedor"):
            self._perguntar(self.ana, conversa, pergunta="Agora")
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5"])


class SemRepetirFerramentasTests(unittest.TestCase):
    def _kit(self):
        chamadas = []
        kit = service._Ferramentas(mapa={}, specs=[], agem=set(), usadas=[], avisos=[])

        def rodar(nome, texto):
            chamadas.append((nome, texto))
            kit.imagens.append(f"img-{texto}")
            if texto == "ruim":
                return ai_provider.ToolOutcome(error="falhou")
            return ai_provider.ToolOutcome(text=f"r-{texto}-{len(chamadas)}")

        kit.executar = rodar
        return kit, chamadas

    def test_nova_tentativa_reaproveita_o_que_ja_foi_consultado(self):
        kit, chamadas = self._kit()
        primeiro = kit.executar_sem_agir("busca", "a")
        kit.executar_sem_agir("busca", "ruim")
        kit.nova_tentativa()
        self.assertEqual(kit.imagens, [])
        self.assertIs(kit.executar_sem_agir("busca", "a"), primeiro)
        self.assertEqual(kit.imagens, ["img-a"])
        # Falha não é reaproveitada.
        kit.executar_sem_agir("busca", "ruim")
        self.assertEqual(chamadas, [("busca", "a"), ("busca", "ruim"), ("busca", "ruim")])
        # Serve também para a tentativa seguinte.
        kit.nova_tentativa()
        self.assertIs(kit.executar_sem_agir("busca", "a"), primeiro)

    def test_na_mesma_tentativa_a_ia_pode_consultar_de_novo(self):
        kit, chamadas = self._kit()
        kit.executar_sem_agir("busca", {"q": "a"})
        kit.executar_sem_agir("busca", {"q": "a"})
        self.assertEqual(len(chamadas), 2)


class SemCreditoTests(unittest.TestCase):
    def test_falta_de_credito_conta_como_limite(self):
        for status, texto, codigo in (
            (400, "Your credit balance is too low to access the Anthropic API.", "limite_provedor"),
            (402, "Insufficient Balance", "limite_provedor"),
            (403, "insufficient_quota: check your billing details", "limite_provedor"),
            (400, "max_tokens: must be positive", "pedido_recusado"),
            (401, "credit balance", "chave_invalida"),
            (403, "not allowed", "sem_permissao"),
        ):
            with self.subTest(status=status, texto=texto):
                self.assertEqual(ai_provider._erro_http(status, texto).code, codigo)

