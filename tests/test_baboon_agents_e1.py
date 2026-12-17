"""Agentes, etapa 1: conflito de edição, renomear conversa e auditoria.

- Duas pessoas editando o mesmo agente: quem salva por cima de uma
  versão que mudou recebe 409 e nada é sobrescrito. Cliente antigo
  (sem expected_updated_at) continua salvando como antes.
- Cada pessoa renomeia só as próprias conversas; renomear não muda a
  ordem da lista nem a limpeza por idade.
- Auditoria filtra por período, agente, pessoa e resultado e exporta
  CSV seguro para planilha (fórmulas neutralizadas), que também fica
  na auditoria.

Tudo com banco SQLite em memória e valores falsos.
"""

import csv
import inspect
import io
import os
import unittest
from datetime import UTC, datetime, timedelta, timezone
from unittest import mock

import test_baboon_assistants as base

from api import baboon_assistants as api
from baboon import assistants_service as service
from models import BaboonAssistantAuditEvent, BaboonConversation
from schemas.baboon_assistants import AssistantSave, ConversationRename, ConversationSummary

FUSO_FALSO = {"SAVANNAZ_TIMEZONE": "America/Sao_Paulo"}


class AgentsE1Tests(unittest.TestCase):
    setUp = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar

    # ------------------------------------------------------------ auxiliares

    def _editar(self, usuario=None, **campos):
        dados = {
            "name": "Assistente RH", "description": "Dúvidas de RH", "instructions": "Responda curto.",
            "provider_id": self.provedor.id, "role_ids": [self.rh.id], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        return service.salvar_assistente(
            self.db, usuario or self.admin, assistant_id=self.assistente.id, **dados
        )

    def _evento(self, *, quando, event="chat.ask", outcome="allowed", ator=None, assistant_id=None, detail=None):
        self.db.add(
            BaboonAssistantAuditEvent(
                created_at=quando, event=event, outcome=outcome,
                actor_user_id=ator.id if ator else None, actor_username=ator.username if ator else None,
                assistant_id=assistant_id, detail=detail,
            )
        )
        self.db.commit()

    def _rota(self, caminho, metodo):
        return next(
            r for r in api.router.routes
            if r.path == caminho and metodo in getattr(r, "methods", set())
        )

    def _permissao_da_rota(self, rota):
        for dependencia in rota.dependant.dependencies:
            chamada = dependencia.call
            if getattr(chamada, "__name__", "") == "verificar_permissao":
                valores = inspect.getclosurevars(chamada).nonlocals
                return valores["resource"], valores["action"]
        return None

    # ------------------------------------------------------------ conflito

    def test_salvar_com_versao_atual_funciona(self):
        versao = self.db.get(type(self.assistente), self.assistente.id).updated_at
        salvo = self._editar(instructions="Novo texto.", expected_updated_at=versao)
        self.assertEqual(salvo.instructions, "Novo texto.")

    def test_salvar_sobre_versao_que_mudou_da_409_e_nao_sobrescreve(self):
        versao_aberta = self.db.get(type(self.assistente), self.assistente.id).updated_at
        # Outra pessoa salva depois que a primeira abriu.
        with mock.patch.object(service, "_utcnow", lambda: versao_aberta + timedelta(seconds=5)):
            self._editar(instructions="Texto da outra pessoa.")
        with self.assertRaises(service.AssistantServiceError) as erro:
            self._editar(instructions="Texto antigo.", expected_updated_at=versao_aberta)
        self.assertEqual(erro.exception.status_code, 409)
        self.assertIn("alterou este agente", erro.exception.message)
        self.db.expire_all()
        self.assertEqual(
            self.db.get(type(self.assistente), self.assistente.id).instructions, "Texto da outra pessoa."
        )

    def test_versao_com_fuso_e_comparada_em_utc(self):
        versao = self.db.get(type(self.assistente), self.assistente.id).updated_at
        com_fuso = versao.replace(tzinfo=UTC).astimezone(timezone(timedelta(hours=-3)))
        salvo = self._editar(instructions="Com fuso.", expected_updated_at=com_fuso)
        self.assertEqual(salvo.instructions, "Com fuso.")

    def test_cliente_antigo_sem_versao_salva_como_antes(self):
        versao = self.db.get(type(self.assistente), self.assistente.id).updated_at
        with mock.patch.object(service, "_utcnow", lambda: versao + timedelta(seconds=5)):
            self._editar(instructions="Outra.")
        self.assertEqual(self._editar(instructions="Sem versão.").instructions, "Sem versão.")

    def test_criar_ignora_versao(self):
        novo = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Novo agente", description=None, instructions="",
            provider_id=None, role_ids=[], source_ids=[], expected_updated_at=datetime(2000, 1, 1),
        )
        self.assertFalse(novo.published)

    def test_schema_aceita_versao_opcional(self):
        self.assertIsNone(AssistantSave(name="X").expected_updated_at)
        self.assertIsNotNone(AssistantSave(name="X", expected_updated_at="2026-12-17T10:00:00.123456").expected_updated_at)

    # ------------------------------------------------------------ renomear conversa

    def test_renomear_a_propria_conversa(self):
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        antes = self.db.get(BaboonConversation, conversa_id).updated_at
        renomeada = service.renomear_conversa(self.db, self.ana, conversa_id, "  Minhas férias  ")
        self.assertEqual(renomeada.title, "Minhas férias")
        ConversationSummary(**service.serializar_conversa_resumo(renomeada))
        self.db.expire_all()
        conversa = self.db.get(BaboonConversation, conversa_id)
        self.assertEqual(conversa.title, "Minhas férias")
        # A ordem da lista e a limpeza por idade não mudam.
        self.assertEqual(conversa.updated_at, antes)
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "conversation.rename")
            .one()
        )
        self.assertEqual(evento.outcome, "changed")
        self.assertEqual(evento.actor_user_id, self.ana.id)
        # O título não vai para a auditoria (pode ter dado pessoal).
        self.assertNotIn("férias", evento.detail or "")

    def test_nova_pergunta_mantem_o_nome_dado(self):
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        service.renomear_conversa(self.db, self.ana, conversa_id, "Nome meu")
        self._perguntar(self.ana, conversa_id, "E a outra dúvida?")
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonConversation, conversa_id).title, "Nome meu")

    def test_renomear_conversa_de_outra_pessoa_da_404(self):
        self.db.add(base.UserRole(user_id=self.bruno.id, role_id=self.rh.id))
        self.db.commit()
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        self.assertEqual(
            self._status(lambda: service.renomear_conversa(self.db, self.bruno, conversa_id, "Invasão")), 404
        )
        self.db.expire_all()
        self.assertNotEqual(self.db.get(BaboonConversation, conversa_id).title, "Invasão")

    def test_renomear_conversa_de_teste_do_rascunho_da_404(self):
        resultado = service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
            question="Oi", draft=True,
        )
        conversa_id = resultado["conversation"]["id"]
        self.assertEqual(
            self._status(lambda: service.renomear_conversa(self.db, self.admin, conversa_id, "X")), 404
        )

    def test_renomear_com_titulo_vazio_ou_longo_da_422(self):
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        self.assertEqual(self._status(lambda: service.renomear_conversa(self.db, self.ana, conversa_id, "   ")), 422)
        self.assertEqual(
            self._status(lambda: service.renomear_conversa(self.db, self.ana, conversa_id, "x" * 121)), 422
        )

    def test_renomear_sem_acesso_ao_agente_da_404(self):
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        self.assertEqual(self._status(lambda: service.renomear_conversa(self.db, self.ana, conversa_id, "X")), 404)

    def test_rota_de_renomear_usa_a_permissao_de_conversar(self):
        rota = self._rota("/baboon/assistants/conversations/{conversation_id}/title", "PUT")
        self.assertEqual(self._permissao_da_rota(rota), ("Assistants", "use"))
        self.assertIs(rota.response_model, ConversationSummary)
        self.assertEqual(ConversationRename(title="Oi").title, "Oi")

    # ------------------------------------------------------------ auditoria: filtros

    def test_filtro_por_periodo_usa_utc(self):
        # 23:30 em São Paulo do dia 10 = 02:30 UTC do dia 11.
        self._evento(quando=datetime(2026, 12, 11, 2, 30), detail="dentro")
        self._evento(quando=datetime(2026, 12, 11, 3, 30), detail="fora")
        sp = timezone(timedelta(hours=-3))
        itens, total = service.listar_auditoria(
            self.db, event="chat.ask",
            start=datetime(2026, 12, 10, 0, 0, tzinfo=sp), end=datetime(2026, 12, 11, 0, 0, tzinfo=sp),
        )
        self.assertEqual([i.detail for i in itens], ["dentro"])
        self.assertEqual(total, 1)

    def test_filtro_por_pessoa_e_resultado(self):
        agora = service._utcnow()
        self._evento(quando=agora, ator=self.ana, outcome="denied", detail="ana-negado")
        self._evento(quando=agora, ator=self.ana, outcome="allowed", detail="ana-ok")
        self._evento(quando=agora, ator=self.bruno, outcome="denied", detail="bruno-negado")
        itens, _ = service.listar_auditoria(self.db, event="chat.ask", actor="AN", outcome="denied")
        self.assertEqual([i.detail for i in itens], ["ana-negado"])

    def test_filtro_por_agente(self):
        agora = service._utcnow()
        self._evento(quando=agora, assistant_id=self.assistente.id, detail="deste")
        self._evento(quando=agora, assistant_id=None, detail="sem")
        itens, _ = service.listar_auditoria(self.db, event="chat.ask", assistant_id=self.assistente.id)
        self.assertEqual([i.detail for i in itens], ["deste"])

    def test_rota_de_auditoria_aceita_os_filtros(self):
        rota = self._rota("/baboon/assistants/audit", "GET")
        nomes = {p.name for p in rota.dependant.query_params}
        self.assertTrue({"start", "end", "actor", "outcome", "assistant_id", "event"} <= nomes)

    # ------------------------------------------------------------ auditoria: CSV

    def test_csv_tem_bom_ponto_e_virgula_e_formulas_neutralizadas(self):
        perigoso = self._user("=HYPERLINK(1)", self.rh)
        self._evento(
            quando=datetime(2026, 12, 11, 2, 30), ator=perigoso, assistant_id=self.assistente.id,
            detail="+SOMA(A1); -1; @x",
        )
        with mock.patch.dict(os.environ, FUSO_FALSO, clear=True):
            texto = service.exportar_auditoria_csv(self.db, self.admin, event="chat.ask")
        self.assertTrue(texto.startswith("\ufeff"))
        linhas = list(csv.reader(io.StringIO(texto.lstrip("\ufeff")), delimiter=";"))
        self.assertEqual(linhas[0][0], "Data e hora (America/Sao_Paulo)")
        linha = linhas[1]
        self.assertEqual(linha[0], "10/12/2026 23:30:00")
        self.assertIn("'=HYPERLINK(1)", linha)
        self.assertIn("'+SOMA(A1); -1; @x", linha)
        self.assertIn("Assistente RH", linha)
        for celula in linha:
            self.assertFalse(celula[:1] in ("=", "+", "-", "@", "\t", "\r"), celula)

    def test_csv_respeita_filtros_e_fica_na_auditoria(self):
        agora = service._utcnow()
        self._evento(quando=agora, ator=self.ana, outcome="denied", detail="sim")
        self._evento(quando=agora, ator=self.ana, outcome="allowed", detail="nao")
        with mock.patch.dict(os.environ, FUSO_FALSO, clear=True):
            texto = service.exportar_auditoria_csv(self.db, self.admin, event="chat.ask", outcome="denied")
        self.assertIn("sim", texto)
        self.assertNotIn("nao", texto)
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "audit.export")
            .one()
        )
        self.assertEqual(evento.actor_user_id, self.admin.id)
        self.assertIn("1 linha", evento.detail)

    def test_rota_do_csv_exige_permissao_de_auditoria(self):
        caminhos = [r.path for r in api.router.routes]
        rota = self._rota("/baboon/assistants/audit/export.csv", "GET")
        self.assertEqual(self._permissao_da_rota(rota), ("Assistants", "audit"))
        nomes = {p.name for p in rota.dependant.query_params}
        self.assertTrue({"start", "end", "actor", "outcome", "assistant_id", "event"} <= nomes)
        self.assertLess(caminhos.index("/baboon/assistants/audit/export.csv"), len(caminhos))

    # ------------------------------------------------ agentes do filtro

    def test_filtro_lista_todos_os_agentes_por_nome_mesmo_sem_publicar(self):
        novo = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Agente Compras", description=None,
            instructions="Responda curto.", provider_id=self.provedor.id,
            role_ids=[self.rh.id], source_ids=[self.fonte.id],
        )
        opcoes = service.agentes_para_filtro_da_auditoria(self.db)
        self.assertEqual(
            opcoes,
            [{"id": novo.id, "name": "Agente Compras"}, {"id": self.assistente.id, "name": "Assistente RH"}],
        )

    def test_rota_dos_agentes_do_filtro_exige_permissao_de_auditoria(self):
        from schemas.baboon_assistants import AuditAssistantOption

        rota = self._rota("/baboon/assistants/audit/assistants", "GET")
        self.assertEqual(self._permissao_da_rota(rota), ("Assistants", "audit"))
        self.assertEqual(rota.response_model, list[AuditAssistantOption])
        self.assertEqual(set(AuditAssistantOption.model_fields), {"id", "name"})


if __name__ == "__main__":
    unittest.main()
