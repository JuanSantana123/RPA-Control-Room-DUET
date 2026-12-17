"""Rascunho e versões publicadas dos Assistentes (dev/prd).

Quem conversa usa a versão publicada: editar o assistente, mandar um
ZIP novo de uma Fonte ou mudar o molde do provedor não muda nada até
publicar de novo. A chave de API e os perfis valem na hora. Quem edita
testa o rascunho numa conversa separada.

Nada aqui chama a API real: provedor, Vault e Fontes são simulados e
só usam valores falsos.
"""

import unittest

import test_baboon_assistants as base

from baboon import provider_template
from baboon import assistants_service as service
from models import (
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantRelease,
    BaboonConversation,
    BaboonSourceVersion,
)
from schemas.baboon_assistants import AskResult, AssistantAdminItem, AssistantReleaseItem


SHA_NOVO = "b" * 64


class AssistantReleasesTests(unittest.TestCase):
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

    def _publicar(self):
        return service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def _nova_versao_da_fonte(self, fonte=None, sha=SHA_NOVO, numero=2):
        self.db.add(
            BaboonSourceVersion(
                source_id=(fonte or self.fonte).id, version_number=numero, sha256=sha, size_bytes=10,
                original_filename="rh2.zip", published_by_user_id=self.admin.id, published_at=service._utcnow(),
            )
        )
        self.db.commit()

    def _versoes(self):
        return service.listar_versoes_do_assistente(self.db, self.admin, self.assistente.id)

    def _eventos(self, evento):
        return self.db.query(BaboonAssistantAuditEvent).filter(BaboonAssistantAuditEvent.event == evento).count()

    # ------------------------------------------------------------ publicar

    def test_publicar_congela_a_versao_1(self):
        versoes = self._versoes()
        self.assertEqual([v["version_number"] for v in versoes], [1])
        AssistantReleaseItem(**versoes[0])
        assistente = self.db.get(BaboonAssistant, self.assistente.id)
        self.assertEqual(assistente.published_release_id, versoes[0]["id"])
        self.assertTrue(versoes[0]["live"])
        congelada = self.db.get(BaboonAssistantRelease, versoes[0]["id"]).snapshot
        self.assertEqual(congelada["instructions"], "Responda curto.")
        self.assertEqual(congelada["provider"]["model"], "claude-opus-5-5")
        versao_1 = self.db.query(BaboonSourceVersion).filter(BaboonSourceVersion.sha256 == base.SHA).one()
        self.assertEqual(
            congelada["sources"], [{"source_id": self.fonte.id, "version_id": versao_1.id, "acting_tools": []}]
        )
        # A chave nunca vai para a versão congelada.
        self.assertNotIn("sk-ant-teste-123", str(congelada))
        self.assertNotIn("api_key", str(congelada))

    def test_editar_muda_so_o_rascunho(self):
        self._editar(instructions="Responda em tópicos.")
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["instructions"], "Responda curto.")
        self._publicar()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["instructions"], "Responda em tópicos.")
        self.assertEqual([v["version_number"] for v in self._versoes()], [2, 1])

    def test_publicar_sem_mudanca_nao_cria_versao_nova(self):
        self._publicar()
        self.assertEqual(len(self._versoes()), 1)

    def test_zip_novo_da_fonte_so_vale_depois_de_publicar(self):
        self._nova_versao_da_fonte()
        self._perguntar(self.ana)
        self.assertEqual(self.buscas[-1][0], base.SHA)
        self._publicar()
        self._perguntar(self.ana)
        self.assertEqual(self.buscas[-1][0], SHA_NOVO)

    def test_molde_e_modelo_do_provedor_congelados_mas_chave_na_hora(self):
        service.salvar_provedor(
            self.db, self.admin, provider_id=self.provedor.id, name="Claude", kind="anthropic",
            model="claude-sonnet-5-5", api_key="sk-ant-nova-456",
        )
        self._perguntar(self.ana)
        enviado = self.respostas[-1]
        self.assertEqual(enviado["model"], "claude-opus-5-5")
        self.assertEqual(enviado["api_key"], "sk-ant-nova-456")

    def test_endereco_do_provedor_mudou_exige_republicar(self):
        molde = service.molde_claude_para("claude-opus-5-5")
        service.salvar_provedor(
            self.db, self.admin, provider_id=self.provedor.id, name="Claude", model="claude-opus-5-5",
            api_key=None, base_url="https://outro-servidor.exemplo/v1", template=molde,
        )
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 409)
        # Nenhum pedido saiu: a chave nunca iria para o endereço antigo.
        self.assertEqual(self.respostas, [])
        self._publicar()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["base_url"], "https://outro-servidor.exemplo/v1")

    def test_chave_no_endereco_desligada_exige_republicar(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["caminho"] = "/chat/completions?key={chave}"
        molde["pedido"]["cabecalhos"] = {}
        provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Chave no link", model="m", api_key="k-falsa",
            base_url="https://ia.exemplo/v1", template=molde, key_in_url=True,
            confirmation=service.CONFIRMACAO_CHAVE_NO_ENDERECO,
        )
        self._editar(provider_id=provedor.id)
        self._publicar()
        self._perguntar(self.ana)
        self.assertEqual(len(self.respostas), 1)
        service.salvar_provedor(
            self.db, self.admin, provider_id=provedor.id, name="Chave no link", model="m", api_key=None,
            base_url="https://ia.exemplo/v1", template=provider_template.molde_pronto("openai"), key_in_url=False,
        )
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 409)
        self.assertEqual(len(self.respostas), 1)

    def test_perfis_valem_na_hora(self):
        self._editar(role_ids=[self.vendas.id])
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 404)

    # ------------------------------------------------------------ voltar versão

    def test_voltar_para_versao_anterior(self):
        v1 = self._versoes()[0]["id"]
        self._editar(instructions="Versão 2.")
        self._publicar()
        service.voltar_para_versao(self.db, self.admin, self.assistente.id, v1)
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["instructions"], "Responda curto.")
        self.assertEqual(self._eventos("assistant.restore"), 1)
        # O rascunho fica como estava.
        self.assertEqual(self.db.get(BaboonAssistant, self.assistente.id).instructions, "Versão 2.")

    def test_voltar_recusa_versao_com_provedor_excluido(self):
        v1 = self._versoes()[0]["id"]
        outro = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Outro", kind="anthropic",
            model="claude-opus-5-5", api_key="sk-ant-outra",
        )
        self._editar(provider_id=outro.id)
        self._publicar()
        service.excluir_provedor(self.db, self.admin, self.provedor.id)
        self.assertEqual(
            self._status(lambda: service.voltar_para_versao(self.db, self.admin, self.assistente.id, v1)), 409
        )

    def test_voltar_so_para_versao_do_proprio_assistente(self):
        outro = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Outro", description=None, instructions="x",
            provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            ai_device_ids=[base.MAQUINA],
        )
        service.publicar_assistente(self.db, self.admin, outro.id, True)
        do_outro = service.listar_versoes_do_assistente(self.db, self.admin, outro.id)[0]["id"]
        self.assertEqual(
            self._status(lambda: service.voltar_para_versao(self.db, self.admin, self.assistente.id, do_outro)), 404
        )

    def test_quem_so_cria_nao_mexe_em_assistente_alheio(self):
        v1 = self._versoes()[0]["id"]
        self.assertEqual(
            self._status(lambda: service.voltar_para_versao(self.db, self.carla, self.assistente.id, v1)), 403
        )
        self.assertEqual(
            self._status(lambda: service.listar_versoes_do_assistente(self.db, self.carla, self.assistente.id)), 403
        )

    # ------------------------------------------------------------ exclusões

    def test_excluir_provedor_da_versao_publicada_recusado(self):
        self.assertEqual(self._status(lambda: service.excluir_provedor(self.db, self.admin, self.provedor.id)), 409)

    def test_excluir_fonte_da_versao_publicada_recusado(self):
        self.assertEqual(self._status(lambda: service.excluir_fonte(self.db, self.admin, self.fonte.id)), 409)

    def test_despublicado_libera_exclusao(self):
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        service.excluir_fonte(self.db, self.admin, self.fonte.id)

    # ------------------------------------------------------------ rascunho

    def test_testar_rascunho_usa_o_rascunho(self):
        self._editar(instructions="Rascunho novo.")
        resultado = service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
            question="Quantos dias?", draft=True,
        )
        AskResult(**resultado)
        self.assertEqual(self.respostas[-1]["instructions"], "Rascunho novo.")
        conversa = self.db.get(BaboonConversation, resultado["conversation"]["id"])
        self.assertTrue(conversa.is_draft)
        # A conversa de teste não aparece entre as conversas de verdade.
        self._grant(self.admin, self.rh)
        self.assertEqual(service.listar_conversas(self.db, self.admin, self.assistente.id), [])

    def test_testar_rascunho_so_para_quem_edita(self):
        perguntar = lambda usuario: service.enviar_pergunta(  # noqa: E731
            self.db, usuario, assistant_id=self.assistente.id, conversation_id=None, question="Oi", draft=True,
        )
        self.assertEqual(self._status(lambda: perguntar(self.carla)), 403)
        self.assertEqual(self._status(lambda: perguntar(self.ana)), 403)

    def test_rascunho_de_assistente_nunca_publicado(self):
        novo = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Da Carla", description=None, instructions="Oi.",
            provider_id=self.provedor.id, role_ids=[], source_ids=[self.fonte.id], ai_device_ids=[base.MAQUINA],
        )
        service.enviar_pergunta(
            self.db, self.carla, assistant_id=novo.id, conversation_id=None, question="Teste", draft=True,
        )
        self.assertEqual(self.respostas[-1]["instructions"], "Oi.")

    def test_conversa_de_rascunho_nao_continua_como_publicada(self):
        resultado = service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None, question="Oi", draft=True,
        )
        conversa = resultado["conversation"]["id"]
        self._grant(self.admin, self.rh)
        self.assertEqual(self._status(lambda: self._perguntar(self.admin, conversa)), 404)
        self.assertEqual(self._status(lambda: service.obter_conversa(self.db, self.admin, conversa)), 404)

    def _grant(self, usuario, papel):
        from models import UserRole

        self.db.add(UserRole(user_id=usuario.id, role_id=papel.id))
        self.db.commit()

    # ------------------------------------------------------------ tela

    def test_admin_mostra_versao_publicada_e_mudancas(self):
        dados = service.serializar_assistente_admin(self.db, self.assistente)
        AssistantAdminItem(**dados, can_edit=True)
        self.assertEqual(dados["published_version"], 1)
        self.assertFalse(dados["draft_changed"])
        self._editar(instructions="Mudou.")
        dados = service.serializar_assistente_admin(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        self.assertTrue(dados["draft_changed"])
        self._nova_versao_da_fonte()
        self._editar(instructions="Responda curto.")
        dados = service.serializar_assistente_admin(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        # ZIP novo também conta como mudança não publicada.
        self.assertTrue(dados["draft_changed"])

    def test_admin_mostra_numero_da_proxima_versao(self):
        # Sem mudanças, publicar de novo reaproveita a v1, mesmo depois de despublicar.
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        dados = service.serializar_assistente_admin(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        self.assertEqual(dados["next_version"], 1)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self.assertEqual(len(self._versoes()), 1)
        self._editar(instructions="Mudou.")
        dados = service.serializar_assistente_admin(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        self.assertEqual(dados["next_version"], 2)
        self._editar(instructions="Responda curto.")
        v1 = self._versoes()[0]["id"]
        self._editar(instructions="Versão 2.")
        self._publicar()
        service.voltar_para_versao(self.db, self.admin, self.assistente.id, v1)
        dados = service.serializar_assistente_admin(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        # Voltou para a v1, mas a próxima publicação é a v3, não a v2.
        self.assertEqual(dados["published_version"], 1)
        self.assertEqual(dados["next_version"], 3)
        AssistantAdminItem(**dados, can_edit=True)

    def test_download_usa_a_versao_publicada(self):
        self._perguntar(self.ana)
        referencia = next(
            r.id for r in self.db.query(base.BaboonMessageReference).all() if r.reference == "ref-ferias"
        )
        vistos = []
        original = service.sources.baixar

        def baixar(sha, *args, **kwargs):
            vistos.append(sha)
            return original(sha, *args, **kwargs)

        self._nova_versao_da_fonte()
        from unittest import mock

        with mock.patch.object(service.sources, "baixar", baixar):
            service.baixar_referencia(self.db, self.ana, referencia)
        self.assertEqual(vistos, [base.SHA])


if __name__ == "__main__":
    unittest.main()
