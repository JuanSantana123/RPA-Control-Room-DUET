"""Provedor de IA com credencial do Cofre e Variáveis globais.

A chave pode vir digitada ou de um campo de uma credencial. Modelo,
endereço e molde aceitam {{global:NOME}}, trocado pelo valor só na hora
de usar. Só valores escritos à mão: nada aqui lê o ambiente real, abre
o Vault de verdade ou chama a rede.
"""

import copy
import inspect
import json
import re
import unittest
from unittest import mock

import httpx2

import test_baboon_assistants as base

from baboon import ai_provider, provider_session, provider_template, provider_values
from baboon import assistants_service as service
from models import (
    BaboonAiProvider,
    BaboonAssistantAuditEvent,
    BaboonAssistantRelease,
    GlobalVariable,
    VaultCredential,
    VaultField,
)
from schemas.baboon_assistants import ProviderItem, ProviderSave
from variables import service as variables_service


CHAVE_DO_COFRE = "chave-falsa-do-cofre-1"
ESCONDIDO = "valor-falso-escondido-9"


class _Base(unittest.TestCase):
    setUp_base = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar

    def setUp(self):
        self.setUp_base()
        ai_provider.esquecer_valores_escondidos()
        self.addCleanup(ai_provider.esquecer_valores_escondidos)
        patch = mock.patch.object(variables_service, "descriptografar", base._decifrar)
        patch.start()
        self.addCleanup(patch.stop)

    def _variavel(self, nome, valor, escondida=False):
        normalizado = nome.lower()
        guardado = base._cifrar(valor, f"global_variable:{normalizado}") if escondida else valor
        variavel = GlobalVariable(name=nome, name_normalized=normalizado, value=guardado, hidden=escondida)
        self.db.add(variavel)
        self.db.commit()
        return variavel

    def _datas(self):
        agora = service._utcnow()
        return {"created_at": agora, "updated_at": agora}

    def _credencial(self, nome="Conta IA", scope="automation", **campos):
        credencial = VaultCredential(name=nome, scope=scope, credential_type="custom", **self._datas())
        self.db.add(credencial)
        self.db.flush()
        for campo, valor in (campos or {"api_key": CHAVE_DO_COFRE}).items():
            self.db.add(VaultField(
                credential_id=credencial.id, name=campo, is_secret=True, encryption_version=2, **self._datas(),
                value=base._cifrar(valor, f"vault_field:{credencial.id}"),
            ))
        self.db.commit()
        return credencial

    def _salvar(self, **campos):
        dados = {
            "provider_id": self.provedor.id, "name": "Claude", "model": "claude-opus-5-5", "api_key": None,
            "base_url": "https://api.anthropic.com/v1", "template": service.molde_claude_para("claude-opus-5-5"),
        }
        dados.update(campos)
        return service.salvar_provedor(self.db, self.admin, **dados)

    def _erro(self, chamada):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            chamada()
        return contexto.exception

    def _testar(self, provedor):
        """Roda Testar conexão e devolve (molde, chave, modelo, endereço)."""
        with mock.patch.object(service.ai_provider, "testar_conexao") as chamada:
            service.testar_provedor(self.db, self.admin, provedor.id)
        return chamada.call_args.args


class ResolverTests(_Base):
    def test_troca_dentro_do_texto_sem_mexer_no_original(self):
        self._variavel("Versao_Api", "2024-10-21")
        original = {"caminho": "/chat?api-version={{global:versao_api}}", "lista": [1, {"a": "{{modelo}}"}]}
        guardado = copy.deepcopy(original)
        novo = provider_values.resolver(self.db, original)
        self.assertEqual(novo, {"caminho": "/chat?api-version=2024-10-21", "lista": [1, {"a": "{{modelo}}"}]})
        self.assertEqual(original, guardado)

    def test_variavel_que_nao_existe_diz_o_nome(self):
        with self.assertRaisesRegex(provider_values.ValorIndisponivel, "NAO_EXISTE"):
            provider_values.resolver(self.db, "{{global:NAO_EXISTE}}")

    def test_nao_le_variavel_do_windows(self):
        with mock.patch.dict("os.environ", {"SO_NO_WINDOWS": "x"}, clear=True):
            with self.assertRaises(provider_values.ValorIndisponivel):
                provider_values.resolver(self.db, "{{global:SO_NO_WINDOWS}}")

    def test_valor_nao_injeta_chave_nem_variavel_do_molde(self):
        for indice, valor in enumerate(("{chave}", "a{{mensagens}}", "x}}", "{{global:OUTRA}}")):
            with self.subTest(valor=valor):
                self._variavel(f"RUIM_{indice}", valor)
                with self.assertRaisesRegex(provider_values.ValorIndisponivel, f"RUIM_{indice}"):
                    provider_values.resolver(self.db, f"{{{{global:RUIM_{indice}}}}}")

    def test_pedacos_que_se_juntam_tambem_nao_injetam(self):
        self._variavel("META_A", "{cha")
        self._variavel("META_B", "ve}")
        with self.assertRaises(provider_values.ValorIndisponivel):
            provider_values.resolver(self.db, "{{global:META_A}}{{global:META_B}}")

    def test_escrita_errada_e_nome_de_campo_sao_recusados(self):
        for valor in ("{{global:}}", "{{global:com espaço}}", "{{global}}", {"{{global:X}}": 1}):
            with self.subTest(valor=valor), self.assertRaises(provider_values.ValorIndisponivel):
                provider_values.resolver(self.db, valor)


class SalvarComVariavelTests(_Base):
    def test_guarda_o_texto_e_usa_o_valor(self):
        self._variavel("MODELO_IA", "claude-haiku-5-5")
        self._variavel("ENDERECO_IA", "https://ia.exemplo/v1")
        self._variavel("ORG", "org-falsa")
        molde = service.molde_claude_para("claude-haiku-5-5")
        molde["pedido"]["cabecalhos"]["X-Org"] = "empresa-{{global:ORG}}"
        self._salvar(model="{{global:MODELO_IA}}", base_url="{{global:ENDERECO_IA}}", template=molde)
        linha = self.db.get(BaboonAiProvider, self.provedor.id)
        self.assertEqual(linha.model, "{{global:MODELO_IA}}")
        self.assertEqual(linha.base_url, "{{global:ENDERECO_IA}}")
        self.assertEqual(linha.template["pedido"]["cabecalhos"]["X-Org"], "empresa-{{global:ORG}}")
        usado, _, modelo, endereco = self._testar(linha)
        self.assertEqual((modelo, endereco), ("claude-haiku-5-5", "https://ia.exemplo/v1"))
        self.assertEqual(usado["pedido"]["cabecalhos"]["X-Org"], "empresa-org-falsa")

    def test_variavel_inexistente_nao_salva(self):
        for campo, valor in (("model", "{{global:FALTA}}"), ("base_url", "https://{{global:FALTA}}/v1")):
            with self.subTest(campo=campo):
                erro = self._erro(lambda c=campo, v=valor: self._salvar(**{c: v}))
                self.assertEqual(erro.status_code, 422)
                self.assertIn("FALTA", str(erro))

    def test_o_valor_resolvido_passa_pela_mesma_validacao(self):
        self._variavel("COM_SENHA", "https://u:s@ia.exemplo/v1")
        self._variavel("COM_ESPACO", "gpt 5")
        self.assertEqual(self._erro(lambda: self._salvar(base_url="{{global:COM_SENHA}}")).status_code, 422)
        self.assertEqual(self._erro(lambda: self._salvar(model="{{global:COM_ESPACO}}")).status_code, 422)

    def test_variavel_nao_poe_chave_fora_do_lugar(self):
        self._variavel("CAMINHO", "/chat?key={chave}")
        molde = service.molde_claude_para("claude-opus-5-5")
        molde["pedido"]["caminho"] = "{{global:CAMINHO}}"
        self.assertEqual(self._erro(lambda: self._salvar(template=molde)).status_code, 422)

    def test_roda_na_nuvem_usa_o_endereco_resolvido(self):
        variavel = self._variavel("ENDERECO_IA", "http://10.0.0.5:11434/v1")
        provedor = self._salvar(base_url="{{global:ENDERECO_IA}}")
        dados = ProviderItem(**service.serializar_provedor(provedor))
        self.assertFalse(dados.runs_in_cloud)
        self.assertIsNone(dados.config_error)
        self.db.delete(variavel)
        self.db.commit()
        dados = ProviderItem(**service.serializar_provedor(provedor))
        self.assertTrue(dados.runs_in_cloud)
        self.assertIn("ENDERECO_IA", dados.config_error)


class UsarComVariavelTests(_Base):
    def _publicar_com(self, **campos):
        self._salvar(**campos)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def test_versao_publicada_guarda_o_texto_e_le_o_valor_de_hoje(self):
        variavel = self._variavel("MODELO_IA", "claude-haiku-5-5")
        self._publicar_com(model="{{global:MODELO_IA}}")
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["model"], "claude-haiku-5-5")
        versao = self.db.query(BaboonAssistantRelease).order_by(BaboonAssistantRelease.id.desc()).first()
        self.assertEqual(versao.snapshot["provider"]["model"], "{{global:MODELO_IA}}")
        variavel.value = "claude-sonnet-5-5"
        self.db.commit()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["model"], "claude-sonnet-5-5")

    def test_trocar_o_servidor_pela_variavel_exige_salvar_o_provedor(self):
        variavel = self._variavel("ENDERECO_IA", "https://ia.exemplo/v1")
        self._publicar_com(base_url="{{global:ENDERECO_IA}}")
        self._perguntar(self.ana)
        enviados = len(self.respostas)
        variavel.value = "https://servidor-de-outro.exemplo/v1"
        self.db.commit()
        # A chave não sai para um servidor que ninguém confirmou.
        self.assertEqual(self._erro(lambda: self._perguntar(self.ana)).status_code, 409)
        self.assertEqual(len(self.respostas), enviados)
        erro = self._erro(lambda: service.testar_provedor(self.db, self.admin, self.provedor.id))
        self.assertIn("salve", str(erro).lower())
        self.assertIn("salve", service.serializar_provedor(self.provedor)["config_error"].lower())
        # Salvar de novo confirma; não precisa publicar outra vez.
        self._salvar(base_url="{{global:ENDERECO_IA}}")
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["base_url"], "https://servidor-de-outro.exemplo/v1")

    def test_chave_no_endereco_tambem_exige_confirmar_o_servidor(self):
        variavel = self._variavel("HOST_IA", "ia.exemplo")
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["caminho"] = "/chat/completions?key={chave}"
        molde["pedido"]["cabecalhos"] = {}
        self._publicar_com(
            base_url="https://{{global:HOST_IA}}/v1", template=molde, key_in_url=True,
            confirmation=service.CONFIRMACAO_CHAVE_NO_ENDERECO,
        )
        self._perguntar(self.ana)
        enviados = len(self.respostas)
        variavel.value = "outro.exemplo"
        self.db.commit()
        self.assertEqual(self._erro(lambda: self._perguntar(self.ana)).status_code, 409)
        self.assertEqual(len(self.respostas), enviados)

    def test_mudar_so_o_caminho_do_endereco_nao_exige_salvar(self):
        variavel = self._variavel("ENDERECO_IA", "https://ia.exemplo/v1")
        self._publicar_com(base_url="{{global:ENDERECO_IA}}")
        variavel.value = "https://ia.exemplo/v2"
        self.db.commit()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["base_url"], "https://ia.exemplo/v2")

    def test_variavel_excluida_chat_generico_e_teste_com_o_nome(self):
        variavel = self._variavel("MODELO_IA", "claude-haiku-5-5")
        self._publicar_com(model="{{global:MODELO_IA}}")
        self.db.delete(variavel)
        self.db.commit()
        erro = self._erro(lambda: self._perguntar(self.ana))
        self.assertEqual(erro.status_code, 409)
        self.assertNotIn("MODELO_IA", str(erro))
        erro = self._erro(lambda: service.testar_provedor(self.db, self.admin, self.provedor.id))
        self.assertIn("MODELO_IA", str(erro))

    def test_nenhum_campo_cru_do_provedor_fora_do_lugar_certo(self):
        """Um campo lido direto mandaria o texto {{global:X}} ao provedor."""
        # _copia_do_provedor guarda o texto na versão; _serve_de_reserva só
        # olha se o molde é de sessão. Nenhuma das duas monta pedido.
        permitidas = {
            "serializar_provedor", "salvar_provedor", "_resolver_provedor", "_copia_do_provedor",
            "_serve_de_reserva",
        }
        padrao = re.compile(r"\b(?:linha|provedor\.linha|provider)\.(?:base_url|template|model)\b")
        culpadas = []
        for nome, funcao in inspect.getmembers(service, inspect.isfunction):
            if funcao.__module__ == service.__name__ and nome not in permitidas:
                if padrao.search(inspect.getsource(funcao)):
                    culpadas.append(nome)
        self.assertEqual(culpadas, [])


class VariavelEscondidaTests(_Base):
    def _molde(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["cabecalhos"]["X-Conta"] = "{{global:CONTA}}"
        return molde

    def test_valor_escondido_e_usado_mas_sai_do_erro_e_do_log(self):
        self._variavel("CONTA", ESCONDIDO, escondida=True)
        provedor = self._salvar(base_url="https://ia.exemplo/v1", template=self._molde())
        recebidos = []

        def recusar(pedido):
            recebidos.append(pedido.headers.get("x-conta"))
            return httpx2.Response(400, json={"error": {"message": f"conta {ESCONDIDO} recusada"}})

        original = ai_provider.testar_conexao

        def testar(*args, **kwargs):
            # Troca a máquina de IA por um provedor falso que recusa.
            kwargs.pop("transport", None)
            return original(*args, transport=httpx2.MockTransport(recusar), **kwargs)

        with mock.patch.object(service.ai_provider, "testar_conexao", testar), \
                mock.patch.object(ai_provider, "log_event") as log:
            erro = self._erro(lambda: service.testar_provedor(self.db, self.admin, provedor.id))
        self.assertEqual(recebidos[0], ESCONDIDO)
        self.assertIn("[oculto]", str(erro))
        self.assertNotIn(ESCONDIDO, str(erro))
        self.assertNotIn(ESCONDIDO, str(log.call_args_list))
        auditoria = [e.detail for e in self.db.query(BaboonAssistantAuditEvent).all()]
        self.assertNotIn(ESCONDIDO, str(auditoria))
        self.assertNotIn(ESCONDIDO, json.dumps(service.serializar_provedor(provedor), default=str))

    def test_sessao_tambem_mascara(self):
        ai_provider.esconder_nos_erros([ESCONDIDO])

        def recusar(pedido):
            return httpx2.Response(400, json={"error": {"message": f"conta {ESCONDIDO} recusada"}})

        with mock.patch.object(provider_session, "log_event") as log:
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                provider_session.testar_conexao(
                    provider_template.molde_pronto("openai_agents"), "chave-falsa", "m", "https://ia.exemplo/v1",
                    transport=httpx2.MockTransport(recusar),
                )
        self.assertIn("[oculto]", contexto.exception.mensagem)
        self.assertNotIn(ESCONDIDO, contexto.exception.mensagem)
        self.assertNotIn(ESCONDIDO, str(log.call_args_list))

    def _recusar_repetindo(self, texto):
        return httpx2.MockTransport(lambda pedido: httpx2.Response(400, json={"error": {"message": texto}}))

    def test_endereco_escondido_some_mesmo_so_com_o_nome_do_servidor(self):
        servidor = "Servidor-Falso-9.exemplo:8443"
        self._variavel("END", f"https://{servidor}/v1", escondida=True)
        self.provedor.base_url = "{{global:END}}"
        endereco = provider_values.resolver(self.db, self.provedor.base_url)
        textos = [f"https://{servidor}/v1/x", servidor, "servidor-falso-9.exemplo", "Servidor-Falso-9.exemplo"]
        casos = [
            (ai_provider, provider_template.molde_pronto("openai")),
            (provider_session, provider_template.molde_pronto("openai_agents")),
        ]
        for modulo, molde in casos:
            for texto in textos:
                with self.subTest(modulo=modulo.__name__, texto=texto), \
                        mock.patch.object(modulo, "log_event") as log:
                    with self.assertRaises(ai_provider.ProviderError) as contexto:
                        modulo.testar_conexao(
                            molde, "chave-falsa", "m", endereco,
                            transport=self._recusar_repetindo(f"host {texto} desconhecido"),
                        )
                    self.assertIn("[oculto]", contexto.exception.mensagem)
                    saida = (contexto.exception.mensagem + str(log.call_args_list)).lower()
                    self.assertNotIn("servidor-falso-9", saida)

    def test_molde_invalido_nao_mostra_o_valor(self):
        self._variavel("CONTA", ESCONDIDO, escondida=True)
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["caminho"] = "{{global:CONTA}}"
        erro = self._erro(lambda: self._salvar(base_url="https://ia.exemplo/v1", template=molde))
        self.assertNotIn(ESCONDIDO, str(erro))


class CredencialTests(_Base):
    def _ligar(self, credencial, campo="api_key", **extras):
        return self._salvar(
            key_source="credential", vault_credential_id=credencial.id, vault_field_name=campo, **extras
        )

    def test_usa_a_credencial_e_apaga_a_chave_digitada(self):
        provedor = self._ligar(self._credencial())
        self.assertIsNone(provedor.api_key_encrypted)
        self.assertEqual(self._testar(provedor)[1], CHAVE_DO_COFRE)
        dados = service.serializar_provedor(provedor)
        item = ProviderItem(**dados)
        self.assertTrue(item.has_api_key)
        self.assertEqual((item.vault_credential_name, item.vault_field_name), ("Conta IA", "api_key"))
        self.assertNotIn(CHAVE_DO_COFRE, json.dumps(dados, default=str))
        auditoria = str([e.detail for e in self.db.query(BaboonAssistantAuditEvent).all()])
        self.assertIn("Conta IA", auditoria)
        self.assertNotIn(CHAVE_DO_COFRE, auditoria)

    def test_trocar_a_senha_no_cofre_vale_na_hora(self):
        credencial = self._credencial()
        self._ligar(credencial)
        # O Cofre apaga e recria os campos ao editar: o vínculo é pelo nome.
        self.db.query(VaultField).filter(VaultField.credential_id == credencial.id).delete()
        self.db.add(VaultField(
            credential_id=credencial.id, name="api_key", is_secret=True, encryption_version=2, **self._datas(),
            value=base._cifrar("chave-falsa-nova", f"vault_field:{credencial.id}"),
        ))
        self.db.commit()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["api_key"], "chave-falsa-nova")

    def test_credencial_ou_campo_que_sumiu_nunca_vira_pedido_sem_chave(self):
        credencial = self._credencial()
        provedor = self._ligar(credencial)
        self.db.query(VaultField).filter(VaultField.credential_id == credencial.id).delete()
        self.db.commit()
        erro = self._erro(lambda: self._testar(provedor))
        self.assertIn("api_key", str(erro))
        self.assertIn("api_key", service.serializar_provedor(provedor)["config_error"])
        self.db.delete(credencial)
        self.db.commit()
        self.db.refresh(provedor)
        self.assertIsNone(provedor.vault_credential_id)
        enviados = len(self.respostas)
        self.assertEqual(self._erro(lambda: self._testar(provedor)).status_code, 409)
        erro = self._erro(lambda: self._perguntar(self.ana))
        self.assertEqual(erro.status_code, 409)
        self.assertNotIn("api_key", str(erro))
        self.assertEqual(len(self.respostas), enviados)
        self.assertIsNotNone(service.serializar_provedor(provedor)["config_error"])

    def test_campo_vazio_ou_com_quebra_de_linha_da_erro(self):
        credencial = self._credencial(vazio=" ", quebrado="a\nb")
        for campo in ("vazio", "quebrado"):
            with self.subTest(campo=campo):
                provedor = self._ligar(credencial, campo)
                self.assertEqual(self._erro(lambda p=provedor: self._testar(p)).status_code, 409)

    def test_recusa_credencial_de_device_campo_inexistente_e_escolha_incompleta(self):
        device = self._credencial("Windows", scope="device")
        boa = self._credencial()
        self.assertEqual(self._erro(lambda: self._ligar(device)).status_code, 422)
        self.assertEqual(self._erro(lambda: self._ligar(boa, "outro")).status_code, 422)
        self.assertEqual(self._erro(lambda: self._salvar(key_source="credential")).status_code, 422)

    def test_voltar_para_chave_digitada(self):
        self._ligar(self._credencial())
        provedor = self._salvar(key_source="typed", api_key="chave-falsa-digitada")
        self.assertIsNone(provedor.vault_credential_id)
        self.assertIsNone(provedor.vault_field_name)
        self.assertEqual(self._testar(provedor)[1], "chave-falsa-digitada")

    def test_digitada_em_branco_mantem_a_digitada_e_nao_herda_a_credencial(self):
        provedor = self._salvar(key_source="typed")
        self.assertEqual(self._testar(provedor)[1], "sk-ant-teste-123")
        self._ligar(self._credencial())
        provedor = self._salvar(key_source="typed")
        self.assertFalse(service.serializar_provedor(provedor)["has_api_key"])

    def test_pedido_antigo_sem_key_source_mantem_o_que_esta_salvo(self):
        self._ligar(self._credencial())
        provedor = self._salvar()
        self.assertEqual(self._testar(provedor)[1], CHAVE_DO_COFRE)
        provedor = self._salvar(api_key="chave-falsa-digitada")
        self.assertEqual(self._testar(provedor)[1], "chave-falsa-digitada")

    def test_quem_so_cria_assistente_nao_ve_a_credencial(self):
        provedor = self._ligar(self._credencial())
        dados = service.serializar_provedor(provedor, para_quem_configura=False)
        self.assertNotIn("Conta IA", str(dados))
        self.assertIsNone(ProviderItem(**dados).vault_field_name)

    def test_payload_aceita_os_campos_novos(self):
        payload = ProviderSave(name="x", key_source="credential", vault_credential_id=1, vault_field_name="api_key")
        self.assertEqual(payload.key_source, "credential")
        self.assertIsNone(ProviderSave(name="x").key_source)

    def test_opcoes_de_credencial_trazem_so_nomes(self):
        credencial = self._credencial(token="valor-falso", usuario="u")
        self._credencial("Windows", scope="device")
        self._variavel("ENDERECO_IA", "https://ia.exemplo/v1")
        self._variavel("CONTA", ESCONDIDO, escondida=True)
        self.assertEqual(
            service.opcoes_de_credencial(self.db),
            [{"id": credencial.id, "name": "Conta IA", "fields": ["token", "usuario"]}],
        )
        self.assertEqual(
            service.opcoes_de_variavel(self.db),
            [{"name": "CONTA", "hidden": True}, {"name": "ENDERECO_IA", "hidden": False}],
        )


if __name__ == "__main__":
    unittest.main()
