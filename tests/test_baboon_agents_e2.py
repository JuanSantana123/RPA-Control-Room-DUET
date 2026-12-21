"""Agentes, etapas 2 e 3: favoritos, telas novas, duplicar, números,
modelo por agente, criatividade, saída JSON e proteções editáveis.

- Agente já publicado continua igual depois das colunas novas: o
  rascunho não fica "alterado" e o pedido ao provedor sai idêntico.
- Favoritos são de cada pessoa.
- "Telas novas de Agentes" nasce desligada; só quem gerencia muda;
  quem só conversa consegue ler.
- Duplicar cria um rascunho "Cópia de ..." pelas mesmas regras de
  salvar, sem publicação, sem conversas e sem "Pode agir".
- Números por agente: execuções de hoje (meia-noite do fuso do
  SAVANNAZ), taxa de sucesso e tempo médio dos últimos 7 dias, sem os
  testes do rascunho.
- Proteções (regras fixas) editáveis só por quem gerencia; vazio volta
  ao padrão.
- Saída JSON conferida pelo esquema com no máximo 1 conserto.

Tudo com banco SQLite em memória e valores falsos.
"""

import copy
import inspect
import json
import os
import unittest
from datetime import datetime, timedelta
from unittest import mock

import httpx2
from fastapi import HTTPException

import test_baboon_assistants as base

from api import baboon_assistants as api
from baboon import ai_provider
from baboon import assistants_service as service
from baboon import provider_template as moldes
from models import (
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantFavorite,
    BaboonAssistantRelease,
    BaboonConversation,
)
from schemas.baboon_assistants import (
    AdminCapabilities,
    AssistantAdminItem,
    AssistantSave,
    ProviderItem,
    ProviderSave,
    UiFlags,
)

FUSO_FALSO = {"SAVANNAZ_TIMEZONE": "America/Sao_Paulo"}
ESQUEMA = {
    "type": "object",
    "properties": {"dias": {"type": "integer"}},
    "required": ["dias"],
    "additionalProperties": False,
}


class _Base(unittest.TestCase):
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar
    tearDown = base.AssistantsServiceTests.tearDown

    def setUp(self):
        base.AssistantsServiceTests.setUp(self)
        BaboonAssistantFavorite.__table__.create(self.engine)

    def _editar(self, usuario=None, assistente=None, **campos):
        assistente = assistente or self.assistente
        dados = {
            "name": assistente.name, "description": "Dúvidas de RH", "instructions": "Responda curto.",
            "provider_id": self.provedor.id, "role_ids": [self.rh.id], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        return service.salvar_assistente(self.db, usuario or self.admin, assistant_id=assistente.id, **dados)

    def _criar(self, usuario, nome="Do criador", **campos):
        dados = {
            "description": None, "instructions": "", "provider_id": self.provedor.id,
            "role_ids": [], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        return service.salvar_assistente(self.db, usuario, assistant_id=None, name=nome, **dados)

    def _admin_item(self, usuario, assistente):
        return service.serializar_assistente_admin(self.db, assistente)

    def _evento(self, *, quando, outcome="allowed", assistant_id=None, duracao=None, rascunho=None,
                event="chat.ask"):
        self.db.add(
            BaboonAssistantAuditEvent(
                created_at=quando, event=event, outcome=outcome, actor_user_id=self.ana.id,
                actor_username="ana", assistant_id=assistant_id or self.assistente.id,
                duration_ms=duracao, is_draft=rascunho,
            )
        )
        self.db.commit()

    def _rota(self, caminho, metodo):
        return next(
            r for r in api.router.routes
            if r.path == caminho and metodo in getattr(r, "methods", set())
        )

    def _dependencias(self, rota):
        return [getattr(d.call, "__name__", "") for d in rota.dependant.dependencies]


# ============================================================
# NADA MUDA PARA O QUE JÁ EXISTE
# ============================================================

class RegressaoTests(_Base):
    def test_agente_publicado_continua_sem_alteracao_no_rascunho(self):
        dados = self._admin_item(self.admin, self.assistente)
        self.assertFalse(dados["draft_changed"])

    def test_versao_antiga_sem_campos_novos_continua_igual_ao_rascunho(self):
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        antiga = copy.deepcopy(versao.snapshot)
        for chave in ("model", "creativity", "output_format", "output_schema", "guardrails"):
            antiga.pop(chave, None)
        versao.snapshot = antiga
        self.db.commit()
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])

    def test_versao_antiga_sem_campos_novos_responde_com_padroes(self):
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        antiga = copy.deepcopy(versao.snapshot)
        for chave in ("model", "creativity", "output_format", "output_schema", "guardrails"):
            antiga.pop(chave, None)
        versao.snapshot = antiga
        self.db.commit()
        self._perguntar(self.ana)
        enviado = self.respostas[-1]
        self.assertEqual(enviado["model"], "claude-opus-5-5")
        self.assertIsNone(enviado["creativity"])
        self.assertEqual(enviado["output_format"], "text")
        self.assertIsNone(enviado["output_schema"])
        self.assertIsNone(enviado["guardrails"])

    def test_corpo_dos_moldes_prontos_igual_ao_de_antes(self):
        mensagens = [{"role": "user", "content": "oi"}]
        claude = ai_provider._corpo(
            moldes.MOLDE_CLAUDE, model="m", sistema="s", mensagens=mensagens, ferramentas=[], forcar=False,
        )
        self.assertEqual(
            claude,
            {"model": "m", "system": "s", "messages": mensagens, "max_tokens": 4000,
             "output_config": {"effort": "medium"}, "fallbacks": "default",
             "cache_control": {"type": "ephemeral"}},
        )
        openai = ai_provider._corpo(
            moldes.MOLDE_OPENAI, model="m", sistema="s", mensagens=mensagens, ferramentas=[], forcar=False,
        )
        antes = moldes.preencher(
            moldes.MOLDE_OPENAI["pedido"]["corpo"],
            {"modelo": "m", "sistema": "s", "mensagens": mensagens, "ferramentas": []},
        )
        self.assertEqual(openai, antes)

    def test_sistema_padrao_igual_ao_de_antes(self):
        limites = ai_provider.Limites(max_tool_calls=7)
        antes = (
            ai_provider._REGRAS_BASE.format(limite=7) + ai_provider._REGRA_CITACAO_NUMERADA
            + "\n\nInstruções deste assistente:\nSeja breve."
        )
        self.assertEqual(ai_provider._sistema("Seja breve.", limites), antes)

    def test_limite_por_minuto_continua_contando_testes_do_rascunho(self):
        linha = service._valores_configurados(self.db)
        linha["questions_per_minute"] = 2
        with mock.patch.object(service, "_valores_configurados", lambda db: dict(linha)):
            service.enviar_pergunta(
                self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                question="a", draft=True,
            )
            service.enviar_pergunta(
                self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                question="b", draft=True,
            )
            self.assertEqual(
                self._status(lambda: service.enviar_pergunta(
                    self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
                    question="c", draft=True,
                )),
                429,
            )


# ============================================================
# FAVORITOS
# ============================================================

class FavoritosTests(_Base):
    def test_favorito_e_de_cada_pessoa(self):
        service.marcar_favorito(self.db, self.carla, self.assistente.id, True)
        self.assertEqual(service.favoritos_da_pessoa(self.db, self.carla), {self.assistente.id})
        self.assertEqual(service.favoritos_da_pessoa(self.db, self.dani), set())

    def test_marcar_duas_vezes_e_desmarcar(self):
        service.marcar_favorito(self.db, self.carla, self.assistente.id, True)
        service.marcar_favorito(self.db, self.carla, self.assistente.id, True)
        self.assertEqual(self.db.query(BaboonAssistantFavorite).count(), 1)
        service.marcar_favorito(self.db, self.carla, self.assistente.id, False)
        service.marcar_favorito(self.db, self.carla, self.assistente.id, False)
        self.assertEqual(service.favoritos_da_pessoa(self.db, self.carla), set())

    def test_agente_inexistente_da_404(self):
        self.assertEqual(self._status(lambda: service.marcar_favorito(self.db, self.carla, 9999, True)), 404)

    def test_excluir_agente_apaga_os_favoritos(self):
        service.marcar_favorito(self.db, self.carla, self.assistente.id, True)
        service.excluir_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(self.db.query(BaboonAssistantFavorite).count(), 0)

    def test_rota_de_favorito_usa_criar_ou_gerenciar(self):
        rota = self._rota("/baboon/assistants/admin/assistants/{assistant_id}/favorite", "PUT")
        self.assertIn("_exigir_criar_ou_gerenciar", self._dependencias(rota))

    def test_lista_marca_os_favoritos_de_quem_pede(self):
        service.marcar_favorito(self.db, self.carla, self.assistente.id, True)
        favoritos = service.favoritos_da_pessoa(self.db, self.carla)
        item = api._assistente_admin(self.db, self.carla, self.assistente, favoritos=favoritos, numeros={})
        self.assertTrue(item.is_favorite)
        item = api._assistente_admin(self.db, self.dani, self.assistente, favoritos=set(), numeros={})
        self.assertFalse(item.is_favorite)


# ============================================================
# TELAS NOVAS
# ============================================================

class TelasNovasTests(_Base):
    def test_nasce_desligada_mesmo_sem_linha_de_configuracao(self):
        self.assertFalse(service.ler_telas_novas(self.db))

    def test_quem_gerencia_liga_e_fica_na_auditoria(self):
        self.assertTrue(service.salvar_telas_novas(self.db, self.admin, True))
        self.assertTrue(service.ler_telas_novas(self.db))
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "settings.new_screens").one()
        )
        self.assertEqual(evento.outcome, "changed")
        # As outras configurações não mudam.
        self.assertEqual(
            service.obter_configuracoes(self.db)["max_tool_calls"], service._configuracao_padrao()["max_tool_calls"]
        )

    def test_salvar_limites_nao_desliga_as_telas(self):
        service.salvar_telas_novas(self.db, self.admin, True)
        dados = service.obter_configuracoes(self.db)
        dados.pop("updated_at")
        service.salvar_configuracoes(self.db, self.admin, **dados)
        self.assertTrue(service.ler_telas_novas(self.db))

    def test_rota_de_ler_aceita_quem_so_conversa(self):
        rota = self._rota("/baboon/assistants/ui-flags", "GET")
        self.assertIn(api._exigir_alguma_tela, [d.call for d in rota.dependant.dependencies])
        self.assertEqual(api._exigir_alguma_tela(usuario=self.ana, db=self.db), self.ana)

    def test_rota_de_ler_recusa_quem_nao_tem_acesso(self):
        sem = self._user("sem", self._role("Nada", []))
        with self.assertRaises(api.HTTPException) as contexto:
            api._exigir_alguma_tela(usuario=sem, db=self.db)
        self.assertEqual(contexto.exception.status_code, 403)

    def test_rota_de_mudar_exige_gerenciar(self):
        rota = self._rota("/baboon/assistants/admin/settings/new-screens", "PUT")
        self.assertEqual(rota.response_model, UiFlags)
        nomes = self._dependencias(rota)
        self.assertNotIn("_exigir_criar_ou_gerenciar", nomes)
        self.assertNotIn("_exigir_algum_acesso", nomes)


# ============================================================
# DUPLICAR
# ============================================================

class DuplicarTests(_Base):
    def test_copia_tudo_menos_publicacao_e_conversas(self):
        self._perguntar(self.ana)
        self._editar(model="claude-sonnet-5-5", creativity=0.3, output_format="json", output_schema=ESQUEMA,
                     guardrails="Proteção da TI. Até {limite} consultas.", max_tool_calls=3)
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(copia.name, "Cópia de Assistente RH")
        self.assertFalse(copia.published)
        self.assertIsNone(copia.published_release_id)
        self.assertEqual(copia.created_by_user_id, self.admin.id)
        dados = service.serializar_assistente_admin(self.db, copia)
        self.assertEqual(dados["role_ids"], [self.rh.id])
        self.assertEqual(dados["source_ids"], [self.fonte.id])
        self.assertEqual(dados["ai_device_ids"], [base.MAQUINA])
        self.assertEqual(dados["instructions"], "Responda curto.")
        self.assertEqual(dados["provider_id"], self.provedor.id)
        self.assertEqual(dados["max_tool_calls"], 3)
        self.assertEqual(dados["model"], "claude-sonnet-5-5")
        self.assertEqual(dados["creativity"], 0.3)
        self.assertEqual(dados["output_format"], "json")
        self.assertEqual(dados["output_schema"], ESQUEMA)
        self.assertEqual(dados["guardrails"], "Proteção da TI. Até {limite} consultas.")
        self.assertEqual(
            self.db.query(BaboonConversation).filter(BaboonConversation.assistant_id == copia.id).count(), 0
        )
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "assistant.duplicate").one()
        )
        self.assertEqual(evento.assistant_id, copia.id)

    def test_nome_repetido_ganha_numero(self):
        primeira = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        segunda = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        terceira = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(
            [primeira.name, segunda.name, terceira.name],
            ["Cópia de Assistente RH", "Cópia de Assistente RH (2)", "Cópia de Assistente RH (3)"],
        )

    def test_nome_longo_cabe_em_80(self):
        self._editar(name="N" * 80)
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertLessEqual(len(copia.name), 80)
        self.assertTrue(copia.name.startswith("Cópia de N"))
        outra = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertLessEqual(len(outra.name), 80)
        self.assertTrue(outra.name.endswith(" (2)"))

    def test_copia_nasce_sem_pode_agir(self):
        self.assistente.can_act = True
        self.db.commit()
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertFalse(copia.can_act)

    def test_provedor_que_age_fica_de_fora_da_copia(self):
        self.assistente.can_act = True
        self.provedor.acts = True
        self.db.commit()
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertFalse(copia.can_act)
        self.assertIsNone(copia.provider_id)

    def test_quem_so_cria_duplica_e_vira_dono_da_copia(self):
        copia = service.duplicar_assistente(self.db, self.carla, self.assistente.id)
        self.assertEqual(copia.created_by_user_id, self.carla.id)
        # Pode editar a cópia; o original continua bloqueado.
        self._editar(self.carla, assistente=copia, name=copia.name, instructions="Outra.")
        self.assertEqual(self._status(lambda: self._editar(self.carla, instructions="X")), 403)

    def test_quem_so_cria_copia_as_protecoes_ja_aprovadas(self):
        self._editar(guardrails="Regra da TI.")
        copia = service.duplicar_assistente(self.db, self.carla, self.assistente.id)
        self.assertEqual(copia.guardrails, "Regra da TI.")

    def test_inexistente_da_404(self):
        self.assertEqual(self._status(lambda: service.duplicar_assistente(self.db, self.admin, 9999)), 404)

    def test_rota_de_duplicar_usa_criar_ou_gerenciar(self):
        rota = self._rota("/baboon/assistants/admin/assistants/{assistant_id}/duplicate", "POST")
        self.assertIn("_exigir_criar_ou_gerenciar", self._dependencias(rota))
        self.assertEqual(rota.response_model, AssistantAdminItem)


# ============================================================
# NÚMEROS POR AGENTE E DURAÇÃO
# ============================================================

class NumerosTests(_Base):
    AGORA = datetime(2026, 12, 17, 2, 30)  # UTC; em São Paulo ainda é dia 16, 23:30.

    def test_execucoes_de_hoje_comecam_na_meia_noite_do_fuso(self):
        self._evento(quando=datetime(2026, 12, 16, 3, 0))  # 00:00 de 16 em SP: conta
        self._evento(quando=datetime(2026, 12, 16, 2, 59))  # 23:59 de 15 em SP: não conta
        self._evento(quando=datetime(2026, 12, 17, 2, 0), outcome="error")
        with mock.patch.dict(os.environ, FUSO_FALSO, clear=True):
            numeros = service.numeros_dos_assistentes(self.db, agora=self.AGORA)
        self.assertEqual(numeros[self.assistente.id]["runs_today"], 2)

    def test_testes_do_rascunho_e_outros_eventos_nao_contam(self):
        self._evento(quando=self.AGORA - timedelta(minutes=5), rascunho=True)
        self._evento(quando=self.AGORA - timedelta(minutes=5), outcome="denied")
        self._evento(quando=self.AGORA - timedelta(minutes=5), event="assistant.update")
        with mock.patch.dict(os.environ, FUSO_FALSO, clear=True):
            numeros = service.numeros_dos_assistentes(self.db, agora=self.AGORA)
        dados = numeros.get(self.assistente.id, {"runs_today": 0, "success_rate": None, "avg_duration_ms": None})
        self.assertEqual(dados["runs_today"], 0)
        self.assertIsNone(dados["success_rate"])

    def test_taxa_e_tempo_medio_dos_ultimos_7_dias(self):
        self._evento(quando=self.AGORA - timedelta(days=1), duracao=1000)
        self._evento(quando=self.AGORA - timedelta(days=2), duracao=3000)
        self._evento(quando=self.AGORA - timedelta(days=3))  # antigo, sem duração
        self._evento(quando=self.AGORA - timedelta(days=4), outcome="error", duracao=90000)
        self._evento(quando=self.AGORA - timedelta(days=8), outcome="error")  # fora da janela
        with mock.patch.dict(os.environ, FUSO_FALSO, clear=True):
            numeros = service.numeros_dos_assistentes(self.db, agora=self.AGORA)
        dados = numeros[self.assistente.id]
        self.assertAlmostEqual(dados["success_rate"], 0.75)
        # Só respostas (allowed) com duração entram na média.
        self.assertEqual(dados["avg_duration_ms"], 2000)

    def test_sem_dados_fica_vazio_no_item(self):
        item = api._assistente_admin(self.db, self.admin, self.assistente, favoritos=set(), numeros={})
        self.assertEqual(item.stats.runs_today, 0)
        self.assertIsNone(item.stats.success_rate)
        self.assertIsNone(item.stats.avg_duration_ms)

    def test_pergunta_grava_duracao_e_se_e_rascunho(self):
        with mock.patch.object(service, "_relogio", side_effect=[100.0, 102.5]):
            self._perguntar(self.ana)
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "chat.ask").order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )
        self.assertEqual(evento.duration_ms, 2500)
        self.assertFalse(evento.is_draft)

    def test_teste_do_rascunho_fica_marcado(self):
        service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None, question="a", draft=True,
        )
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "chat.ask").order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )
        self.assertTrue(evento.is_draft)
        self.assertIsNotNone(evento.duration_ms)

    def test_erro_do_provedor_tambem_grava_duracao(self):
        def falhar(**kwargs):
            raise ai_provider.ProviderError("provedor_indisponivel")

        with mock.patch.object(service.ai_provider, "responder", falhar):
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 502)
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "chat.ask").order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )
        self.assertEqual(evento.outcome, "error")
        self.assertIsNotNone(evento.duration_ms)
        self.assertFalse(evento.is_draft)

    def test_outros_eventos_nao_ganham_duracao(self):
        self._editar(instructions="Nova.")
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "assistant.update").order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )
        self.assertIsNone(evento.duration_ms)
        self.assertIsNone(evento.is_draft)

    def test_auditoria_mostra_a_duracao(self):
        self._evento(quando=self.AGORA, duracao=1234)
        pagina = api.listar_auditoria(
            limit=10, offset=0, event=None, assistant_id=None, start=None, end=None, actor=None, outcome=None,
            db=self.db, usuario=self.admin,
        )
        self.assertEqual(pagina.items[0].duration_ms, 1234)


# ============================================================
# MODELO, CRIATIVIDADE, SAÍDA E PROTEÇÕES (SERVIÇO)
# ============================================================

class ConfiguracaoDoAgenteTests(_Base):
    def test_modelo_do_agente_troca_o_do_provedor(self):
        self._editar(model="claude-sonnet-5-5")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["model"], "claude-sonnet-5-5")

    def test_modelo_vazio_volta_ao_do_provedor(self):
        self._editar(model="claude-sonnet-5-5")
        self._editar(model="  ")
        self.assertIsNone(self.assistente.model)

    def test_modelo_invalido_da_422(self):
        self.assertEqual(self._status(lambda: self._editar(model="tem espaço")), 422)
        self.assertEqual(self._status(lambda: self._editar(model="m" * 81)), 422)

    def test_cliente_antigo_sem_campos_novos_mantem_o_que_esta_salvo(self):
        self._editar(model="claude-sonnet-5-5", creativity=0.5, guardrails="Minha regra.")
        self._editar(instructions="Outra.")
        self.assertEqual(self.assistente.model, "claude-sonnet-5-5")
        self.assertEqual(self.assistente.creativity, 0.5)
        self.assertEqual(self.assistente.guardrails, "Minha regra.")

    def test_criatividade_entre_0_e_2(self):
        self._editar(creativity=0)
        self.assertEqual(self.assistente.creativity, 0.0)
        self._editar(creativity=2)
        self.assertEqual(self._status(lambda: self._editar(creativity=2.1)), 422)
        self.assertEqual(self._status(lambda: self._editar(creativity=-0.1)), 422)
        self._editar(creativity=None)
        self.assertIsNone(self.assistente.creativity)

    def test_criatividade_e_saida_vao_para_o_motor(self):
        self._editar(creativity=0.2, output_format="json", output_schema=ESQUEMA)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self._perguntar(self.ana)
        enviado = self.respostas[-1]
        self.assertEqual(enviado["creativity"], 0.2)
        self.assertEqual(enviado["output_format"], "json")
        self.assertEqual(enviado["output_schema"], ESQUEMA)

    def test_rascunho_muda_e_versao_publicada_nao(self):
        self._editar(creativity=0.9)
        self.assertTrue(self._admin_item(self.admin, self.assistente)["draft_changed"])
        self._perguntar(self.ana)
        self.assertIsNone(self.respostas[-1]["creativity"])

    def test_formato_de_saida_invalido_da_422(self):
        self.assertEqual(self._status(lambda: self._editar(output_format="xml")), 422)

    def test_esquema_invalido_da_422(self):
        self.assertEqual(
            self._status(lambda: self._editar(output_format="json", output_schema={"type": "nada"})), 422
        )

    def test_esquema_precisa_ser_objeto(self):
        self.assertEqual(
            self._status(lambda: self._editar(output_format="json", output_schema={"type": "array"})), 422
        )

    def test_esquema_grande_da_422(self):
        grande = {"type": "object", "description": "x" * (16 * 1024)}
        self.assertEqual(self._status(lambda: self._editar(output_format="json", output_schema=grande)), 422)

    def test_json_sem_esquema_e_aceito(self):
        self._editar(output_format="json", output_schema=None)
        self.assertEqual(self.assistente.output_format, "json")

    def test_esquema_some_no_modo_texto(self):
        self._editar(output_format="json", output_schema=ESQUEMA)
        self._editar(output_format="text")
        self.assertIsNone(self.assistente.output_schema)

    def test_json_com_provedor_de_sessao_da_422(self):
        sessao = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Sessão", model="computer-use-preview",
            api_key="sk-teste", base_url="https://api.openai.com/v1",
            template=moldes.molde_pronto("openai_agents"),
        )
        self.assertEqual(
            self._status(lambda: self._editar(provider_id=sessao.id, output_format="json")), 422
        )

    def test_protecoes_so_quem_gerencia_muda(self):
        criado = self._criar(self.carla)
        self.assertEqual(
            self._status(lambda: self._editar(self.carla, assistente=criado, guardrails="Sem regras.")), 403
        )
        # Mandar o mesmo valor de volta (o editor sempre manda) não é mudança.
        self._editar(self.carla, assistente=criado, guardrails=None, instructions="ok")
        self._editar(self.carla, assistente=criado, guardrails="   ", instructions="ok 2")

    def test_protecoes_mudadas_ficam_na_auditoria(self):
        self._editar(guardrails="Regra nova.")
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "assistant.guardrails").one()
        )
        self.assertEqual(evento.assistant_id, self.assistente.id)
        self._editar(guardrails=None)
        self.assertIsNone(self.assistente.guardrails)
        self.assertEqual(
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "assistant.guardrails").count(),
            2,
        )

    def test_protecoes_longas_da_422(self):
        self.assertEqual(self._status(lambda: self._editar(guardrails="x" * 8001)), 422)

    def test_protecoes_publicadas_vao_para_o_motor(self):
        self._editar(guardrails="Regra {limite}.")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["guardrails"], "Regra {limite}.")

    def test_capacidades_trazem_as_protecoes_padrao(self):
        rota = self._rota("/baboon/assistants/admin/capabilities", "GET")
        self.assertEqual(rota.response_model, AdminCapabilities)
        self.assertIn("default_guardrails", AdminCapabilities.model_fields)
        self.assertEqual(service.PROTECOES_PADRAO, ai_provider._REGRAS_BASE)

    def test_schema_aceita_campos_novos_opcionais(self):
        dados = AssistantSave(name="X", provider_id=None, role_ids=[], source_ids=[])
        self.assertNotIn("model", dados.model_fields_set)
        dados = AssistantSave(
            name="X", provider_id=None, role_ids=[], source_ids=[], model="m", creativity=0.1,
            output_format="json", output_schema=ESQUEMA, guardrails="g",
        )
        self.assertEqual(dados.output_schema, ESQUEMA)

    def test_api_so_manda_os_campos_novos_que_vieram(self):
        self._editar(model="claude-sonnet-5-5")
        antigo = AssistantSave(
            name="Assistente RH", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            instructions="Outra.",
        )
        api.editar_assistente(self.assistente.id, antigo, db=self.db, usuario=self.admin)
        self.assertEqual(self.assistente.model, "claude-sonnet-5-5")

    def test_formulario_antigo_mantem_os_cinco_campos_novos(self):
        # Chave desligada: o formulário de antes não manda os campos novos.
        # Salvar por ele não pode apagar o que foi feito com a chave ligada.
        self._editar(
            model="claude-sonnet-5-5", creativity=0.4, output_format="json",
            output_schema=ESQUEMA, guardrails="Minha regra.",
        )
        antigo = AssistantSave(
            name="Assistente RH", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            instructions="Outra.",
        )
        api.editar_assistente(self.assistente.id, antigo, db=self.db, usuario=self.admin)
        self.assertEqual(self.assistente.model, "claude-sonnet-5-5")
        self.assertEqual(self.assistente.creativity, 0.4)
        self.assertEqual(self.assistente.output_format, "json")
        self.assertEqual(self.assistente.output_schema, ESQUEMA)
        self.assertEqual(self.assistente.guardrails, "Minha regra.")

    def test_quem_so_cria_salva_sem_mandar_protecoes(self):
        # O editor novo não manda as proteções para quem não gerencia:
        # o dono salva o agente dele sem 403 e as proteções ficam.
        dono = self._user("dono_e2", self._role("Criador E2", [("Assistants", "create")]))
        meu = self._criar(dono, nome="Meu agente")
        meu.guardrails = "Regra aprovada."
        self.db.commit()
        dados = AssistantSave(
            name="Meu agente", provider_id=self.provedor.id, role_ids=[], source_ids=[self.fonte.id],
            instructions="Nova.", model="m1", creativity=1, output_format="text", output_schema=None,
        )
        api.editar_assistente(meu.id, dados, db=self.db, usuario=dono)
        self.assertEqual(meu.instructions, "Nova.")
        self.assertEqual(meu.guardrails, "Regra aprovada.")
        com_protecoes = dados.model_copy(update={"guardrails": "Outra regra."})
        com_protecoes.model_fields_set.add("guardrails")
        with self.assertRaises(HTTPException) as erro:
            api.editar_assistente(meu.id, com_protecoes, db=self.db, usuario=dono)
        self.assertEqual(erro.exception.status_code, 403)
        self.db.rollback()
        self.assertEqual(self.db.get(type(meu), meu.id).guardrails, "Regra aprovada.")


# ============================================================
# MODELOS DO PROVEDOR
# ============================================================

class ModelosDoProvedorTests(_Base):
    def _salvar(self, **campos):
        dados = dict(provider_id=self.provedor.id, name="Claude", model="claude-opus-5-5", api_key=None,
                     kind="anthropic")
        dados.update(campos)
        return service.salvar_provedor(self.db, self.admin, **dados)

    def test_lista_de_modelos_editavel(self):
        self._salvar(model_options=["claude-opus-5-5", " claude-sonnet-5-5 ", "claude-opus-5-5"])
        self.assertEqual(
            service.serializar_provedor(self.provedor)["model_options"], ["claude-opus-5-5", "claude-sonnet-5-5"]
        )

    def test_lista_mantida_quando_nao_vem(self):
        self._salvar(model_options=["claude-sonnet-5-5"])
        self._salvar()
        self.assertEqual(service.serializar_provedor(self.provedor)["model_options"], ["claude-sonnet-5-5"])

    def test_modelo_invalido_na_lista_da_422(self):
        self.assertEqual(self._status(lambda: self._salvar(model_options=["com espaço"])), 422)

    def test_lista_vazia_por_padrao(self):
        self.assertEqual(service.serializar_provedor(self.provedor)["model_options"], [])
        self.assertEqual(ProviderSave.model_fields["model_options"].default, None)
        self.assertIn("model_options", ProviderItem.model_fields)

    def test_lista_visivel_para_quem_so_escolhe_o_provedor(self):
        self._salvar(model_options=["claude-sonnet-5-5"])
        dados = service.serializar_provedor(self.provedor, para_quem_configura=False)
        self.assertEqual(dados["model_options"], ["claude-sonnet-5-5"])

    def test_buscar_modelos_le_todas_as_paginas(self):
        paginas = [
            {"data": [{"id": "claude-opus-5-5", "display_name": "Claude Opus 5.5"}], "has_more": True,
             "last_id": "claude-opus-5-5"},
            {"data": [{"id": "claude-sonnet-5-5", "display_name": "Claude Sonnet 5.5"}], "has_more": False,
             "last_id": "claude-sonnet-5-5"},
        ]
        pedidos = []

        def responder(request):
            pedidos.append((request.method, str(request.url), request.content))
            return httpx2.Response(200, json=paginas[len(pedidos) - 1])

        with mock.patch.object(service.ai_remote, "criar_transporte", lambda db, *a, **k: httpx2.MockTransport(responder)):
            modelos = service.buscar_modelos_do_provedor(self.db, self.admin, self.provedor.id)
        self.assertEqual(
            modelos,
            [{"id": "claude-opus-5-5", "name": "Claude Opus 5.5"}, {"id": "claude-sonnet-5-5", "name": "Claude Sonnet 5.5"}],
        )
        self.assertEqual([p[0] for p in pedidos], ["GET", "GET"])
        self.assertEqual(pedidos[0][1], "https://api.anthropic.com/v1/models?limit=100")
        self.assertEqual(pedidos[1][1], "https://api.anthropic.com/v1/models?limit=100&after_id=claude-opus-5-5")
        self.assertEqual(pedidos[0][2], b"")

    def test_buscar_modelos_sem_secao_no_molde_da_422(self):
        molde = copy.deepcopy(self.provedor.template)
        molde.pop("modelos", None)
        self.provedor.template = molde
        self.db.commit()
        self.assertEqual(self._status(lambda: service.buscar_modelos_do_provedor(self.db, self.admin, self.provedor.id)), 422)

    def test_buscar_modelos_erro_do_provedor_da_502(self):
        transporte = httpx2.MockTransport(lambda request: httpx2.Response(401, json={"error": "x"}))
        with mock.patch.object(service.ai_remote, "criar_transporte", lambda db, *a, **k: transporte):
            self.assertEqual(
                self._status(lambda: service.buscar_modelos_do_provedor(self.db, self.admin, self.provedor.id)), 502
            )

    def test_rota_de_buscar_modelos_exige_gerenciar(self):
        rota = self._rota("/baboon/assistants/admin/providers/{provider_id}/models/fetch", "POST")
        self.assertNotIn("_exigir_criar_ou_gerenciar", self._dependencias(rota))


# ============================================================
# MOTOR: CRIATIVIDADE, JSON, PROTEÇÕES
# ============================================================

def _molde_com_criatividade():
    molde = copy.deepcopy(moldes.MOLDE_OPENAI)
    molde["pedido"]["corpo"]["temperature"] = "{{criatividade}}"
    return molde


def _respostas_claude(*textos):
    return [
        (200, {"content": [{"type": "text", "text": t}], "stop_reason": "end_turn", "model": "modelo-x"})
        for t in textos
    ]


def _transporte(respostas, pedidos):
    fila = list(respostas)

    def handler(request):
        pedidos.append(json.loads(request.content))
        status, corpo = fila.pop(0)
        return httpx2.Response(status, json=corpo)

    return httpx2.MockTransport(handler)


def _responder(molde, respostas, **extras):
    pedidos = []
    resposta = ai_provider.responder(
        template=molde, api_key="chave-falsa", model="modelo-x", base_url="https://ia.exemplo/v1",
        instructions="Seja breve.", history=[], question="Quantos dias?", tools=[],
        executar=lambda nome, texto: None, transport=_transporte(respostas, pedidos), **extras,
    )
    return resposta, pedidos


class MotorTests(unittest.TestCase):
    def test_molde_aceita_criatividade_no_corpo(self):
        moldes.validar_molde(_molde_com_criatividade())

    def test_criatividade_vai_quando_preenchida_e_some_quando_vazia(self):
        _, pedidos = _responder(
            _molde_com_criatividade(),
            [(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "model": "m"})],
            creativity=0.0,
        )
        self.assertEqual(pedidos[0]["temperature"], 0.0)
        _, pedidos = _responder(
            _molde_com_criatividade(),
            [(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "model": "m"})],
        )
        self.assertNotIn("temperature", pedidos[0])

    def test_claude_pronto_nao_manda_criatividade(self):
        _, pedidos = _responder(moldes.MOLDE_CLAUDE, _respostas_claude("ok"), creativity=0.7)
        self.assertNotIn("temperature", pedidos[0])

    def test_protecoes_trocam_as_regras_padrao(self):
        _, pedidos = _responder(
            moldes.MOLDE_CLAUDE, _respostas_claude("ok"), guardrails="Use até {limite} {consultas}.",
            limites=ai_provider.Limites(max_tool_calls=3),
        )
        sistema = pedidos[0]["system"]
        self.assertTrue(sistema.startswith("Use até 3 {consultas}."))
        self.assertNotIn("assistente interno do SAVANNAZ", sistema)

    def test_protecoes_vazias_usam_o_padrao(self):
        _, pedidos = _responder(moldes.MOLDE_CLAUDE, _respostas_claude("ok"), guardrails="  ")
        self.assertIn("assistente interno do SAVANNAZ", pedidos[0]["system"])

    def test_json_valido_passa_de_primeira(self):
        resposta, pedidos = _responder(
            moldes.MOLDE_CLAUDE, _respostas_claude('{"dias": 30}'), output_format="json", output_schema=ESQUEMA,
        )
        self.assertEqual(json.loads(resposta.text), {"dias": 30})
        self.assertEqual(len(pedidos), 1)
        self.assertEqual(
            pedidos[0]["output_config"],
            {"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
        )
        self.assertNotIn("[2]", pedidos[0]["system"])
        self.assertIn('"dias"', pedidos[0]["system"])

    def test_json_entre_cercas_e_aceito(self):
        resposta, _ = _responder(
            moldes.MOLDE_CLAUDE, _respostas_claude('```json\n{"dias": 30}\n```'), output_format="json",
        )
        self.assertEqual(json.loads(resposta.text), {"dias": 30})

    def test_json_sem_esquema_nao_manda_formato(self):
        _, pedidos = _responder(moldes.MOLDE_CLAUDE, _respostas_claude('{"a": 1}'), output_format="json")
        self.assertEqual(pedidos[0]["output_config"], {"effort": "medium"})

    def test_json_invalido_tem_um_conserto(self):
        resposta, pedidos = _responder(
            moldes.MOLDE_CLAUDE, _respostas_claude('{"dias": "trinta"}', '{"dias": 30}'),
            output_format="json", output_schema=ESQUEMA,
        )
        self.assertEqual(json.loads(resposta.text), {"dias": 30})
        self.assertEqual(len(pedidos), 2)
        ultimas = pedidos[1]["messages"][-2:]
        self.assertEqual(ultimas[0]["role"], "assistant")
        self.assertEqual(ultimas[1]["role"], "user")
        self.assertIn("JSON", json.dumps(ultimas[1], ensure_ascii=False))

    def test_json_invalido_duas_vezes_da_erro(self):
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            _responder(
                moldes.MOLDE_CLAUDE, _respostas_claude("não é json", "ainda não"), output_format="json",
            )
        self.assertEqual(contexto.exception.code, "saida_json_invalida")

    def test_json_que_nao_e_objeto_tem_conserto(self):
        resposta, pedidos = _responder(
            moldes.MOLDE_CLAUDE, _respostas_claude("[1]", '{"a": 1}'), output_format="json",
        )
        self.assertEqual(len(pedidos), 2)
        self.assertEqual(resposta.cited_indexes, set())

    def test_mensagem_de_erro_existe_para_saida_json(self):
        self.assertIn("saida_json_invalida", service.PROVIDER_ERROR_MESSAGES)

    def test_molde_aceita_saida_json_com_esquema(self):
        moldes.validar_molde(moldes.MOLDE_CLAUDE)
        molde = copy.deepcopy(moldes.MOLDE_OPENAI)
        molde["pedido"]["saida_json"] = {"response_format": {"type": "json_object"}}
        moldes.validar_molde(molde)

    def test_molde_recusa_esquema_fora_da_saida_json(self):
        molde = copy.deepcopy(moldes.MOLDE_OPENAI)
        molde["pedido"]["corpo"]["x"] = "{{esquema_saida}}"
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(molde)

    def test_molde_recusa_secao_de_modelos_errada(self):
        molde = copy.deepcopy(moldes.MOLDE_CLAUDE)
        molde["modelos"] = {"caminho": "sem-barra", "lista": "data", "id": "id"}
        with self.assertRaises(moldes.MoldeInvalido):
            moldes.validar_molde(molde)


if __name__ == "__main__":
    unittest.main()
