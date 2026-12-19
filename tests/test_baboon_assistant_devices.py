"""Máquinas de IA escolhidas em cada assistente.

- o assistente escolhe as máquinas (Devices com Função IA ou RPA e IA);
  nada vem marcado e máquina nova nunca entra sozinha;
- publicar exige ao menos 1 máquina que ainda seja de IA;
- a pergunta (chat comum e Fontes) e o download só usam as máquinas
  escolhidas na versão em uso; Testar conexão e Testar Fonte usam
  qualquer máquina;
- versão publicada antes desta mudança não tem máquinas: para de
  responder com aviso até alguém escolher e publicar de novo.
"""

import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

import test_baboon_assistants as base

from api import baboon_assistants as api
from baboon import ai_access, ai_remote, source_remote, sources
from baboon import assistants_service as service
from models import (
    Agent,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantDevice,
    BaboonAssistantRelease,
    BaboonAssistantReleaseDevice,
    BaboonConversation,
    BaboonMessage,
    BaboonMessageReference,
)
from schemas.baboon_assistants import AiDeviceOption, AssistantAdminItem, AssistantSave

SEM_MAQUINA_PRD = "Este agente ainda não tem máquina de IA escolhida. Fale com o administrador."
SEM_MAQUINA_RASCUNHO = "Escolha ao menos uma máquina de IA neste agente para testar."


def _device(agent_id):
    return source_remote.DeviceIa(
        agent_id=agent_id, name=agent_id, host="10.0.0.1", port=8443, tls_cert_sha256="ab" * 32,
        token_encrypted="t", credential_id=1, modo="sem_tela", max_concurrent=4,
    )


class AssistantDevicesTests(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar

    def setUp(self):
        self.setUp_base()
        base.criar_maquina_ia(self.db, "ia-2")
        base.criar_maquina_ia(self.db, "ia-rpa", workload_role="rpa_ai")

    # ------------------------------------------------------------ auxiliares

    def _salvar(self, usuario=None, assistant_id="atual", **campos):
        dados = {
            "name": "Assistente RH", "description": "Dúvidas de RH", "instructions": "Responda curto.",
            "provider_id": self.provedor.id, "role_ids": [self.rh.id], "source_ids": [self.fonte.id],
        }
        dados.update(campos)
        alvo = self.assistente.id if assistant_id == "atual" else assistant_id
        return service.salvar_assistente(self.db, usuario or self.admin, assistant_id=alvo, **dados)

    def _publicar(self, assistente=None):
        return service.publicar_assistente(self.db, self.admin, (assistente or self.assistente).id, True)

    def _admin(self, assistente=None):
        return service.serializar_assistente_admin(self.db, assistente or self.assistente)

    def _erro(self, chamada):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            chamada()
        return contexto.exception

    def _versao_antiga_sem_maquinas(self):
        """Como fica um assistente publicado antes desta mudança."""

        self.db.query(BaboonAssistantDevice).delete()
        self.db.query(BaboonAssistantReleaseDevice).delete()
        self.db.commit()
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        copia = dict(versao.snapshot)
        copia.pop("ai_devices", None)
        versao.snapshot = copia
        self.db.commit()

    def _candidatos_com(self, executor, devices):
        with mock.patch.object(source_remote, "listar_devices_ia", lambda _db: list(devices)):
            return [d.agent_id for d in executor._candidatos()]

    # ------------------------------------------------------------ salvar

    def test_salvar_guarda_as_maquinas_escolhidas(self):
        self._salvar(ai_device_ids=["ia-2", base.MAQUINA, "ia-2"])
        self.assertEqual(self._admin()["ai_device_ids"], sorted(["ia-2", base.MAQUINA]))

    def test_novo_assistente_comeca_sem_maquina(self):
        novo = self._salvar(assistant_id=None, name="Novo")
        self.assertEqual(self._admin(novo)["ai_device_ids"], [])

    def test_cliente_antigo_sem_maquinas_mantem_a_lista(self):
        self._salvar(ai_device_ids=["ia-2"])
        self._salvar(instructions="Outra.")
        self.assertEqual(self._admin()["ai_device_ids"], ["ia-2"])
        self.assertIsNone(AssistantSave(name="x", role_ids=[], source_ids=[]).ai_device_ids)

    def test_salvar_lista_vazia_tira_todas(self):
        self._salvar(ai_device_ids=[])
        self.assertEqual(self._admin()["ai_device_ids"], [])

    def test_aceita_rpa_e_ia_e_maquina_offline(self):
        base.criar_maquina_ia(self.db, "ia-off", status="offline")
        self._salvar(ai_device_ids=["ia-rpa", "ia-off"])
        self.assertEqual(self._admin()["ai_device_ids"], ["ia-off", "ia-rpa"])

    def test_salvar_recusa_maquina_que_nao_e_de_ia(self):
        base.criar_maquina_ia(self.db, "so-rpa", workload_role="rpa", name="VM Só RPA")
        base.criar_maquina_ia(self.db, "excluida", is_active=0, name="VM Excluída")
        for agent_id, trecho in (("so-rpa", "VM Só RPA"), ("excluida", "excluida"), ("nao-existe", "nao-existe")):
            with self.subTest(agent_id=agent_id):
                erro = self._erro(lambda: self._salvar(ai_device_ids=[base.MAQUINA, agent_id]))
                self.assertEqual(erro.status_code, 422)
                self.assertIn(trecho, erro.message)
                self.assertIn("Função IA ou RPA e IA", erro.message)
        self.assertEqual(self._admin()["ai_device_ids"], [base.MAQUINA])

    def test_auditoria_do_salvar_tem_as_maquinas(self):
        self._salvar(ai_device_ids=["ia-2"])
        evento = (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == "assistant.update")
            .order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )
        self.assertIn("maquinas=['ia-2']", evento.detail)

    # ------------------------------------------------------------ publicar

    def test_publicar_sem_maquina_e_recusado(self):
        novo = self._salvar(assistant_id=None, name="Novo")
        erro = self._erro(lambda: self._publicar(novo))
        self.assertEqual(erro.status_code, 422)
        self.assertIn("Escolha ao menos uma máquina de IA", erro.message)
        self.assertFalse(self.db.get(BaboonAssistant, novo.id).published)

    def test_publicar_com_maquinas_que_deixaram_de_ser_de_ia_e_recusado(self):
        self._salvar(ai_device_ids=["ia-2"])
        self.db.get(Agent, "ia-2").workload_role = "rpa"
        self.db.commit()
        erro = self._erro(lambda: self._publicar())
        self.assertEqual(erro.status_code, 422)
        self.assertIn("Escolha ao menos uma máquina de IA", erro.message)

    def test_publicar_basta_uma_maquina_valida(self):
        self._salvar(ai_device_ids=["ia-2", base.MAQUINA])
        self.db.get(Agent, "ia-2").is_active = 0
        self.db.commit()
        self._publicar()

    def test_versao_guarda_as_maquinas_e_rascunho_mudado_aparece(self):
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        self.assertEqual(versao.snapshot["ai_devices"], [base.MAQUINA])
        self.assertFalse(self._admin()["draft_changed"])
        self._salvar(ai_device_ids=[base.MAQUINA, "ia-2"])
        self.assertTrue(self._admin()["draft_changed"])

    def test_versao_antiga_sem_maquinas_nao_marca_rascunho_mudado(self):
        self._versao_antiga_sem_maquinas()
        dados = self._admin()
        self.assertFalse(dados["draft_changed"])
        self.assertTrue(dados["live_without_ai_devices"])
        AssistantAdminItem(**dados, can_edit=True)

    def test_aviso_so_aparece_quando_publicado_sem_maquinas(self):
        self.assertFalse(self._admin()["live_without_ai_devices"])
        novo = self._salvar(assistant_id=None, name="Novo")
        self.assertFalse(self._admin(novo)["live_without_ai_devices"])

    def test_voltar_para_versao_sem_maquinas_usa_as_de_hoje(self):
        self._versao_antiga_sem_maquinas()
        antiga = self.assistente.published_release_id
        self._salvar(ai_device_ids=["ia-2"], instructions="Nova.")
        self._publicar()
        service.voltar_para_versao(self.db, self.admin, self.assistente.id, antiga)
        self.assertEqual(service._config_publicada(self.db, self.assistente).ai_devices, ["ia-2"])

    def test_voltar_sem_nenhuma_maquina_de_ia_e_recusado(self):
        self._versao_antiga_sem_maquinas()
        antiga = self.assistente.published_release_id
        self._salvar(ai_device_ids=["ia-2"], instructions="Nova.")
        self._publicar()
        self.db.get(Agent, "ia-2").workload_role = "rpa"
        self.db.commit()
        erro = self._erro(lambda: service.voltar_para_versao(self.db, self.admin, self.assistente.id, antiga))
        self.assertEqual(erro.status_code, 409)
        self.assertIn("máquina que ainda seja de IA", erro.message)

    # ------------------------------------------------------------ perguntar

    def test_versao_publicada_sem_maquinas_nao_responde(self):
        self._versao_antiga_sem_maquinas()
        conversas = self.db.query(BaboonConversation).count()
        mensagens = self.db.query(BaboonMessage).count()
        erro = self._erro(lambda: self._perguntar(self.ana))
        self.assertEqual((erro.status_code, erro.message), (409, SEM_MAQUINA_PRD))
        self.assertEqual(self.respostas, [])
        # Recusada antes de gravar: nem conversa, nem mensagem.
        self.assertEqual(self.db.query(BaboonConversation).count(), conversas)
        self.assertEqual(self.db.query(BaboonMessage).count(), mensagens)

    def test_rascunho_sem_maquinas_nao_testa(self):
        self._salvar(ai_device_ids=[])
        erro = self._erro(lambda: service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None, question="Oi", draft=True,
        ))
        self.assertEqual((erro.status_code, erro.message), (409, SEM_MAQUINA_RASCUNHO))

    def test_chat_comum_so_usa_as_maquinas_da_versao(self):
        self._salvar(ai_device_ids=["ia-2"])
        self._publicar()
        self._perguntar(self.ana)
        transporte = self.respostas[-1]["transport"]
        self.assertIsInstance(transporte, ai_remote.TransporteNaMaquina)
        todas = [_device(base.MAQUINA), _device("ia-2"), _device("ia-rpa")]
        self.assertEqual(self._candidatos_com(transporte.executor, todas), ["ia-2"])

    def test_fontes_so_usam_as_maquinas_da_versao(self):
        executores = []
        original = service._preparar_execucao

        def espiar(db, fonte, executor=None, *versao):
            executores.append(executor)
            return original(db, fonte, executor, *versao)

        with mock.patch.object(service, "_preparar_execucao", espiar):
            self._perguntar(self.ana)
        todas = [_device("ia-2"), _device(base.MAQUINA)]
        self.assertEqual(self._candidatos_com(executores[0], todas), [base.MAQUINA])

    def test_rascunho_usa_as_maquinas_do_rascunho(self):
        self._salvar(ai_device_ids=["ia-rpa"])
        service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None, question="Oi", draft=True,
        )
        todas = [_device(base.MAQUINA), _device("ia-rpa")]
        self.assertEqual(self._candidatos_com(self.respostas[-1]["transport"].executor, todas), ["ia-rpa"])

    def test_download_usa_as_maquinas_da_versao(self):
        self._perguntar(self.ana)
        referencia = self.db.query(BaboonMessageReference).first()
        executores = []

        def fake_baixar(sha, ref, config, credencial, timeout=60, executor=None):
            executores.append(executor)
            return ("ferias.pdf", b"%PDF")

        self._salvar(ai_device_ids=["ia-2"])  # muda só o rascunho
        with mock.patch.object(service.sources, "baixar", fake_baixar):
            service.baixar_referencia(self.db, self.ana, referencia.id)
        todas = [_device("ia-2"), _device(base.MAQUINA)]
        self.assertEqual(self._candidatos_com(executores[0], todas), [base.MAQUINA])

    def test_maquina_escolhida_fora_do_ar_da_sem_maquina_ia(self):
        executor = source_remote.ExecutorRemoto(None, devices=[_device("outra")], permitidos=["ia-2"])
        with self.assertRaises(sources.SourceError) as erro:
            executor("a" * 64, {"operacao": "ferramenta"}, 20, 1000)
        self.assertEqual(erro.exception.code, "sem_maquina_ia")

    def test_testes_de_conexao_usam_qualquer_maquina(self):
        chamadas = []
        with mock.patch.object(service.ai_provider, "testar_conexao", lambda *a, **k: chamadas.append(k)):
            service.testar_provedor(self.db, self.admin, self.provedor.id)
        todas = [_device("x"), _device("y")]
        self.assertEqual(self._candidatos_com(chamadas[0]["transport"].executor, todas), ["x", "y"])

    # ------------------------------------------------------------ opções

    def test_opcoes_listam_so_maquinas_de_ia_sem_endereco(self):
        base.criar_maquina_ia(self.db, "so-rpa", workload_role="rpa")
        base.criar_maquina_ia(self.db, "excluida", is_active=0)
        base.criar_maquina_ia(self.db, "ia-off", status="offline")
        opcoes = service.opcoes_de_maquinas_ia(self.db)
        self.assertEqual([o["agent_id"] for o in opcoes], ["ia-2", "ia-off", "ia-rpa", base.MAQUINA])
        self.assertEqual(set(opcoes[0]), {"agent_id", "name", "workload_role", "available"})
        disponivel = {o["agent_id"]: o["available"] for o in opcoes}
        self.assertEqual(disponivel, {"ia-2": True, "ia-off": False, "ia-rpa": True, base.MAQUINA: True})
        for opcao in opcoes:
            AiDeviceOption(**opcao)

    def test_endpoint_de_opcoes(self):
        # A rota roda em outra thread e o SQLite em memória não sai desta:
        # as respostas do banco são lidas aqui antes.
        opcoes = service.opcoes_de_maquinas_ia(self.db)
        pode = {
            usuario.id: {
                acao: service.usuario_tem_permissao(usuario, self.db, "Assistants", acao)
                for acao in ("create", "manage")
            }
            for usuario in (self.carla, self.ana)
        }
        app = FastAPI()
        app.include_router(api.router)
        app.dependency_overrides[api.get_db] = lambda: None
        usuario = {"atual": self.carla}
        app.dependency_overrides[api.get_usuario_atual] = lambda: usuario["atual"]
        permissao = mock.patch.object(
            api, "usuario_tem_permissao", lambda quem, _db, _recurso, acao: pode[quem.id][acao]
        )
        permissao_ia = mock.patch.object(ai_access, "usuario_tem_permissao", lambda *_a: False)
        lista = mock.patch.object(service, "opcoes_de_maquinas_ia", lambda _db: opcoes)
        with permissao, permissao_ia, lista, TestClient(app) as cliente:
            resposta = cliente.get("/baboon/assistants/admin/ai-device-options")
            self.assertEqual(resposta.status_code, 200)
            corpo = resposta.json()
            self.assertIn("ia-2", [o["agent_id"] for o in corpo])
            self.assertNotIn("10.0.0.1", resposta.text)
            usuario["atual"] = self.ana
            self.assertEqual(cliente.get("/baboon/assistants/admin/ai-device-options").status_code, 403)

    # ------------------------------------------------------------ auditoria

    def _maquinas_falsas(self, *devices):
        """O executor de verdade escolhe o Device; só a ida ao Cheetah é falsa."""

        return [
            mock.patch.object(source_remote, "listar_devices_ia", lambda _db: list(devices)),
            mock.patch.object(source_remote, "_executar_no_device", lambda *a: b"saida"),
            mock.patch.object(source_remote, "descriptografar_agent_token", lambda t: "claro"),
            mock.patch.object(source_remote, "soltar_banco", lambda db: None),
        ]

    def _ultimo(self, evento):
        return (
            self.db.query(BaboonAssistantAuditEvent)
            .filter(BaboonAssistantAuditEvent.event == evento)
            .order_by(BaboonAssistantAuditEvent.id.desc())
            .first()
        )

    def test_auditoria_da_pergunta_diz_a_maquina_da_ia_e_da_fonte(self):
        original = service.ai_provider.responder

        def responder(**kwargs):
            kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            return original(**kwargs)

        def ferramenta(sha, nome, permitidas, texto, config, credencial, timeout=20, executor=None, age=False):
            executor(sha, {}, timeout, 1000)
            return sources.ToolOutput(resultados=[])

        patches = self._maquinas_falsas(_device(base.MAQUINA)) + [
            mock.patch.object(service.ai_provider, "responder", responder),
            mock.patch.object(service.sources, "executar_ferramenta", ferramenta),
        ]
        for patch in patches:
            patch.start()
        try:
            self._perguntar(self.ana)
        finally:
            for patch in patches:
                patch.stop()
        detalhe = self._ultimo("chat.ask").detail
        self.assertTrue(
            detalhe.startswith(f"ia={base.MAQUINA} ({base.MAQUINA}); fonte={base.MAQUINA} ({base.MAQUINA}); modo="),
            detalhe,
        )

    def test_auditoria_da_pergunta_que_falhou_diz_a_maquina(self):
        def responder(**kwargs):
            kwargs["transport"].executor("a" * 64, {}, 20, 1000)
            raise service.ai_provider.ProviderError("http_500")

        patches = self._maquinas_falsas(_device(base.MAQUINA)) + [
            mock.patch.object(service.ai_provider, "responder", responder),
        ]
        for patch in patches:
            patch.start()
        try:
            self._erro(lambda: self._perguntar(self.ana))
        finally:
            for patch in patches:
                patch.stop()
        evento = self._ultimo("chat.ask")
        self.assertEqual(evento.outcome, "error")
        self.assertTrue(evento.detail.startswith(f"ia={base.MAQUINA} ({base.MAQUINA}); modo="), evento.detail)

    def test_auditoria_do_download_diz_a_maquina(self):
        self._perguntar(self.ana)
        referencia = self.db.query(BaboonMessageReference).first()

        def baixar(sha, ref, config, credencial, timeout=60, executor=None):
            executor(sha, {}, timeout, 1000)
            return ("ferias.pdf", b"%PDF")

        patches = self._maquinas_falsas(_device(base.MAQUINA)) + [
            mock.patch.object(service.sources, "baixar", baixar),
        ]
        for patch in patches:
            patch.start()
        try:
            service.baixar_referencia(self.db, self.ana, referencia.id)
        finally:
            for patch in patches:
                patch.stop()
        self.assertTrue(
            self._ultimo("chat.download").detail.startswith(f"fonte={base.MAQUINA} ({base.MAQUINA})"),
        )

    def test_evento_sem_maquina_fica_como_antes(self):
        self._salvar(ai_device_ids=["ia-2"])
        self.assertFalse(self._ultimo("assistant.update").detail.startswith(("ia=", "fonte=")))


if __name__ == "__main__":
    unittest.main()
