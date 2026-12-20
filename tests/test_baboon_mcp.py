"""Servidores MCP de fora usados pelos agentes (E4).

Cobre tabelas, regras de banco e o serviço que cadastra servidores,
liga ferramentas aos agentes e guarda o login de cada pessoa.
"""

import base64
import hashlib
import json
import unittest
from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import test_baboon_assistants as base

from sqlalchemy.exc import IntegrityError

from baboon import ai_provider, sources
from baboon import assistants_service as service
from baboon import mcp_service
from models import (
    BaboonAssistantAuditEvent,
    BaboonAssistantMcpServer,
    BaboonAssistantRunStep,
    BaboonMcpOauthState,
    BaboonMcpServer,
    BaboonMcpServerDevice,
    BaboonMcpUserToken,
    VaultCredential,
    VaultField,
)
from models.assistants import ASSISTANT_RUN_STEP_KINDS

from test_baboon_mcp_bridge_fonte import PNG_B64


class _Base(unittest.TestCase):
    _role = base.AssistantsServiceTests._role
    _user = base.AssistantsServiceTests._user
    _status = base.AssistantsServiceTests._status
    _perguntar = base.AssistantsServiceTests._perguntar
    setUp = base.AssistantsServiceTests.setUp
    tearDown = base.AssistantsServiceTests.tearDown

    def _servidor(self, name="Power BI", **campos):
        dados = {"name": name, "transport": "http", "url": "https://mcp.exemplo.test/mcp"}
        dados.update(campos)
        servidor = BaboonMcpServer(**dados)
        self.db.add(servidor)
        self.db.commit()
        return servidor


class ModeloMcpTests(_Base):
    def test_nome_do_servidor_e_unico(self):
        self._servidor("Power BI")
        self.db.add(BaboonMcpServer(name="Power BI", transport="stdio", command="npx"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_padroes_do_servidor(self):
        servidor = self._servidor()
        self.db.refresh(servidor)
        self.assertEqual(servidor.auth_mode, "none")
        self.assertEqual(servidor.timeout_seconds, 60)

    def test_transport_invalido_e_recusado(self):
        self.db.add(BaboonMcpServer(name="X", transport="sse"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_auth_mode_invalido_e_recusado(self):
        self.db.add(BaboonMcpServer(name="X", transport="http", url="https://x.test", auth_mode="basic"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_um_login_por_pessoa_em_cada_servidor(self):
        servidor = self._servidor()
        self.db.add(BaboonMcpUserToken(server_id=servidor.id, user_id=self.ana.id, tokens_encrypted="a"))
        self.db.commit()
        self.db.add(BaboonMcpUserToken(server_id=servidor.id, user_id=self.ana.id, tokens_encrypted="b"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_excluir_servidor_apaga_dependentes(self):
        servidor = self._servidor()
        agora = service._utcnow()
        self.db.add_all([
            BaboonMcpUserToken(server_id=servidor.id, user_id=self.ana.id, tokens_encrypted="a"),
            BaboonMcpOauthState(
                state_hash="f" * 64, server_id=servidor.id, user_id=self.ana.id,
                verifier_encrypted="v", redirect_uri="https://lion.test/mcp/retorno",
                created_at=agora, expires_at=agora + timedelta(minutes=10),
            ),
            BaboonMcpServerDevice(server_id=servidor.id, agent_id=base.MAQUINA),
            BaboonAssistantMcpServer(assistant_id=self.assistente.id, server_id=servidor.id, tools=["listar"]),
        ])
        self.db.commit()

        self.db.delete(servidor)
        self.db.commit()

        for modelo in (BaboonMcpUserToken, BaboonMcpOauthState, BaboonMcpServerDevice, BaboonAssistantMcpServer):
            self.assertEqual(self.db.query(modelo).count(), 0, modelo.__name__)

    def test_etapa_mcp_e_aceita(self):
        self.assertIn("mcp", ASSISTANT_RUN_STEP_KINDS)
        checks = [
            str(c.sqltext) for c in BaboonAssistantRunStep.__table__.constraints if hasattr(c, "sqltext")
        ]
        self.assertTrue(any("'mcp'" in check for check in checks), checks)


FERRAMENTAS = [
    {
        "name": "listar_relatorios",
        "title": "Listar relatórios",
        "description": "Lista os relatórios.",
        "input_schema": {"type": "object", "properties": {"pasta": {"type": "string"}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "apagar relatório",
        "title": None,
        "description": "Apaga um relatório.",
        "input_schema": {"type": "object", "properties": {"id": {"type": "string"}}},
        "annotations": {"destructiveHint": True},
    },
]


class _ComPonte(_Base):
    """Ponte falsa: nada sai para a rede; guarda o que o Lion mandaria."""

    def setUp(self):
        super().setUp()
        self.pedidos = []
        self.respostas_ponte = {}

        def ponte(config, credencial, *, executor, timeout, age=False, funcao="mcp"):
            self.pedidos.append(
                {"config": config, "credencial": credencial, "executor": executor,
                 "timeout": timeout, "age": age, "funcao": funcao}
            )
            resposta = self.respostas_ponte.get(config.get("op"))
            if isinstance(resposta, Exception):
                raise resposta
            if callable(resposta):
                return resposta(config, credencial)
            return resposta or {"ok": False, "codigo": "sem_resposta", "mensagem": "sem resposta falsa"}

        patch = mock.patch.object(mcp_service.mcp_bridge, "rodar", ponte)
        patch.start()
        self.patches.append(patch)

    def _cofre(self, nome="Cofre MCP", campos=None):
        agora = service._utcnow()
        credencial = VaultCredential(
            name=nome, scope="automation", credential_type="custom", created_at=agora, updated_at=agora,
        )
        self.db.add(credencial)
        self.db.flush()
        for campo, valor in (campos or {"token": "tk-falso"}).items():
            self.db.add(
                VaultField(
                    credential_id=credencial.id, name=campo, is_secret=True, encryption_version=2,
                    value=base._cifrar(valor, f"vault_field:{credencial.id}"), created_at=agora, updated_at=agora,
                )
            )
        self.db.commit()
        return credencial

    def _salvar(self, server_id=None, **campos):
        dados = {"name": "Power BI", "transport": "http", "url": "https://mcp.exemplo.test/mcp"}
        dados.update(campos)
        return mcp_service.salvar_servidor(self.db, self.admin, server_id=server_id, **dados)

    def _com_ferramentas(self, servidor, politicas=None):
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2026-07-28", "tools": FERRAMENTAS, "server_info": {"name": "pbi"},
        }
        mcp_service.testar_servidor(self.db, self.admin, servidor.id)
        if politicas:
            servidor = self._salvar(server_id=servidor.id, name=servidor.name, tool_policies=politicas)
        return self.db.get(BaboonMcpServer, servidor.id)


class CadastroDeServidorTests(_ComPonte):
    def test_salva_e_serializa_sem_segredo(self):
        cofre = self._cofre(campos={"token": "tk-falso"})
        servidor = self._salvar(
            auth_mode="vault", auth={"token_field": "token", "header": "X-Api-Key", "prefix": ""},
            vault_credential_id=cofre.id, headers={"X-Org": "dxc"}, device_ids=[base.MAQUINA],
            timeout_seconds=90,
        )
        dados = mcp_service.serializar_servidor(self.db, servidor)
        self.assertEqual(dados["name"], "Power BI")
        self.assertEqual(dados["device_ids"], [base.MAQUINA])
        self.assertEqual(dados["vault_credential_name"], "Cofre MCP")
        self.assertEqual(dados["timeout_seconds"], 90)
        self.assertEqual(dados["tools"], [])
        self.assertEqual(dados["used_by"], [])
        self.assertNotIn("tk-falso", json.dumps(dados, default=str))

    def test_nome_repetido_da_409(self):
        self._salvar()
        self.assertEqual(self._status(lambda: self._salvar(name="power bi")), 409)

    def test_regras_do_transporte(self):
        self.assertEqual(self._status(lambda: self._salvar(transport="stdio", url=None)), 422)
        self.assertEqual(self._status(lambda: self._salvar(url="ftp://x.test")), 422)
        self.assertEqual(self._status(lambda: self._salvar(transport="sse")), 422)
        local = self._salvar(name="Local", transport="stdio", url=None, command="npx", args=["-y", "pbi-mcp"])
        self.assertEqual(local.command, "npx")
        self.assertIsNone(local.url)

    def test_stdio_so_aceita_sem_login_ou_cofre(self):
        for modo in ("client_credentials", "oauth_user"):
            with self.subTest(modo=modo):
                self.assertEqual(
                    self._status(lambda: self._salvar(transport="stdio", url=None, command="npx", auth_mode=modo)),
                    422,
                )

    def test_cofre_exige_campo_existente(self):
        cofre = self._cofre(campos={"token": "tk-falso"})
        self.assertEqual(
            self._status(lambda: self._salvar(auth_mode="vault", vault_credential_id=cofre.id,
                                              auth={"token_field": "outro"})),
            422,
        )
        self.assertEqual(self._status(lambda: self._salvar(auth_mode="vault", auth={"token_field": "token"})), 422)
        self.assertEqual(
            self._status(lambda: self._salvar(
                name="Local", transport="stdio", url=None, command="npx", auth_mode="vault",
                vault_credential_id=cofre.id, secret_env={"PBI_TOKEN": "nao_existe"},
            )),
            422,
        )

    def test_chave_de_login_desconhecida_e_recusada(self):
        self.assertEqual(self._status(lambda: self._salvar(auth={"senha": "x"})), 422)

    def test_tempo_e_maquinas_validados(self):
        self.assertEqual(self._status(lambda: self._salvar(timeout_seconds=0)), 422)
        self.assertEqual(self._status(lambda: self._salvar(timeout_seconds=3601)), 422)
        self.assertEqual(self._status(lambda: self._salvar(device_ids=["nao-existe"])), 422)

    def test_politica_so_para_ferramenta_conhecida(self):
        servidor = self._salvar()
        self.assertEqual(
            self._status(lambda: self._salvar(server_id=servidor.id, tool_policies={"listar_relatorios": "read"})),
            422,
        )
        servidor = self._com_ferramentas(servidor)
        self.assertEqual(
            self._status(lambda: self._salvar(server_id=servidor.id, tool_policies={"listar_relatorios": "talvez"})),
            422,
        )
        salvo = self._salvar(server_id=servidor.id, tool_policies={"listar_relatorios": "read"})
        politicas = {t["name"]: t["policy"] for t in mcp_service.serializar_servidor(self.db, salvo)["tools"]}
        self.assertEqual(politicas, {"listar_relatorios": "read", "apagar relatório": "act"})

    def test_excluir_em_uso_da_409(self):
        servidor = self._com_ferramentas(self._salvar())
        self._ligar(servidor, ["listar_relatorios"])
        self.assertEqual(self._status(lambda: mcp_service.excluir_servidor(self.db, self.admin, servidor.id)), 409)
        self._ligar(servidor, None, publicar=False)
        # Fora do rascunho, mas ainda na versão no ar: continua em uso.
        self.assertEqual(self._status(lambda: mcp_service.excluir_servidor(self.db, self.admin, servidor.id)), 409)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        mcp_service.excluir_servidor(self.db, self.admin, servidor.id)
        self.assertIsNone(self.db.get(BaboonMcpServer, servidor.id))

    def _ligar(self, servidor, ferramentas, publicar=True):
        ligacoes = [] if ferramentas is None else [{"server_id": servidor.id, "tools": ferramentas}]
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            mcp_servers=ligacoes,
        )
        if publicar:
            service.publicar_assistente(self.db, self.admin, self.assistente.id, True)


class TestarServidorTests(_ComPonte):
    def _testar_com_icone(self, servidor, icone):
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2025-06-18", "tools": FERRAMENTAS, "server_info": {}, "icon": icone,
        }
        self.assertTrue(mcp_service.testar_servidor(self.db, self.admin, servidor.id)["ok"])
        return mcp_service.serializar_servidor(self.db, servidor, self.admin)["icon"]

    def test_testar_guarda_o_icone_e_so_aceita_imagem_de_verdade(self):
        png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
        servidor = self._salvar(device_ids=[base.MAQUINA])
        self.assertIsNone(mcp_service.serializar_servidor(self.db, servidor, self.admin)["icon"])
        self.assertEqual(self._testar_com_icone(servidor, png), png)
        ruins = [
            None, 5, "https://exemplo.test/a.png", "data:image/svg+xml;base64,PHN2Zy8+",
            "data:image/png;base64,PHNjcmlwdD4=", png.replace("image/png", "image/jpeg"), png + '" onerror="x',
            "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * mcp_service.MAX_ICONE_BYTES).decode(),
        ]
        for ruim in ruins:
            self._testar_com_icone(servidor, png)
            self.assertIsNone(self._testar_com_icone(servidor, ruim))

    def test_icone_fica_ao_editar_o_nome_e_sai_ao_trocar_o_endereco(self):
        png = "data:image/png;base64," + PNG_B64
        servidor = self._salvar(device_ids=[base.MAQUINA])
        self._testar_com_icone(servidor, png)
        servidor = self._salvar(server_id=servidor.id, description="Outra descrição")
        self.assertEqual(servidor.icon, png)
        servidor = self._salvar(server_id=servidor.id, url="https://outro.exemplo.test/mcp")
        self.assertIsNone(servidor.icon)

    def test_testar_grava_ferramentas_e_usa_o_cofre(self):
        cofre = self._cofre(campos={"token": "tk-falso"})
        servidor = self._salvar(
            auth_mode="vault", auth={"token_field": "token"}, vault_credential_id=cofre.id,
            device_ids=[base.MAQUINA],
        )
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2025-06-18", "tools": FERRAMENTAS, "server_info": {},
        }
        resultado = mcp_service.testar_servidor(self.db, self.admin, servidor.id)
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["tools_count"], 2)
        pedido = self.pedidos[-1]
        self.assertEqual(pedido["config"]["op"], "listar")
        self.assertEqual(pedido["config"]["auth"]["mode"], "vault")
        self.assertEqual(pedido["credencial"], {"token": "tk-falso"})
        self.assertEqual(pedido["executor"]._permitidos, frozenset([base.MAQUINA]))
        self.db.refresh(servidor)
        self.assertEqual(servidor.protocol_version, "2025-06-18")
        self.assertEqual([t["name"] for t in servidor.tools], ["listar_relatorios", "apagar relatório"])
        self.assertIsNotNone(servidor.tools_updated_at)
        eventos = self.db.query(BaboonAssistantAuditEvent).filter_by(event="mcp.test").all()
        self.assertEqual([e.outcome for e in eventos], ["allowed"])

    def test_testar_numa_maquina_escolhida(self):
        base.criar_maquina_ia(self.db, "ia-dois")
        servidor = self._salvar()
        self.respostas_ponte["listar"] = {"ok": True, "protocol_version": "2026-07-28", "tools": [], "server_info": {}}
        mcp_service.testar_servidor(self.db, self.admin, servidor.id, agent_id="ia-dois")
        self.assertEqual(self.pedidos[-1]["executor"]._permitidos, frozenset(["ia-dois"]))
        self.assertEqual(
            self._status(lambda: mcp_service.testar_servidor(self.db, self.admin, servidor.id, agent_id="nao-existe")),
            422,
        )

    def test_falha_nao_apaga_ferramentas_e_explica(self):
        servidor = self._com_ferramentas(self._salvar())
        self.respostas_ponte["listar"] = {"ok": False, "codigo": "sem_conexao", "mensagem": "Não consegui conectar."}
        resultado = mcp_service.testar_servidor(self.db, self.admin, servidor.id)
        self.assertFalse(resultado["ok"])
        self.assertIn("conectar", resultado["message"])
        self.db.refresh(servidor)
        self.assertEqual(len(servidor.tools), 2)

    def test_bloqueio_do_cloudflare_chega_na_tela(self):
        servidor = self._salvar()
        aviso = "O servidor MCP recusou o acesso (HTTP 403, bloqueio do Cloudflare do servidor)."
        self.respostas_ponte["listar"] = {"ok": False, "codigo": "sem_permissao", "mensagem": aviso}
        resultado = mcp_service.testar_servidor(self.db, self.admin, servidor.id)
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["message"], aviso)

    def test_maquina_fora_vira_mensagem(self):
        servidor = self._salvar()
        self.respostas_ponte["listar"] = sources.SourceError("sem_maquina_ia")
        resultado = mcp_service.testar_servidor(self.db, self.admin, servidor.id)
        self.assertFalse(resultado["ok"])
        self.assertTrue(resultado["message"])

    def test_descobrir_login(self):
        self.respostas_ponte["descobrir"] = {
            "ok": True, "authorization_endpoint": "https://login.test/authorize",
            "token_endpoint": "https://login.test/token", "registration_endpoint": "",
            "scopes_supported": ["read"], "resource": "https://mcp.exemplo.test/mcp", "pkce_s256": True,
        }
        dados = mcp_service.descobrir_login(self.db, self.admin, "https://mcp.exemplo.test/mcp")
        self.assertTrue(dados["ok"])
        self.assertEqual(dados["token_endpoint"], "https://login.test/token")
        self.assertEqual(self.pedidos[-1]["config"]["op"], "descobrir")
        self.assertEqual(self._status(lambda: mcp_service.descobrir_login(self.db, self.admin, "file:///x")), 422)


class LoginDaPessoaTests(_ComPonte):
    AUTH = {
        "authorization_endpoint": "https://login.test/authorize",
        "token_endpoint": "https://login.test/token",
        "client_id": "app-lion",
        "scopes": ["Dataset.Read.All"],
        "resource": "https://mcp.exemplo.test/mcp",
    }
    RETORNO = "https://lion.test/agentes/mcp/retorno"

    def _servidor_oauth(self):
        return self._salvar(auth_mode="oauth_user", auth=dict(self.AUTH))

    def _iniciar(self, servidor, usuario=None):
        dados = mcp_service.iniciar_login(self.db, usuario or self.ana, servidor.id, self.RETORNO)
        return parse_qs(urlsplit(dados["authorization_url"]).query)

    def test_iniciar_usa_pkce_e_guarda_so_o_hash(self):
        servidor = self._servidor_oauth()
        query = self._iniciar(servidor)
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["client_id"], ["app-lion"])
        self.assertEqual(query["redirect_uri"], [self.RETORNO])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], ["Dataset.Read.All"])
        self.assertEqual(query["resource"], ["https://mcp.exemplo.test/mcp"])
        estado = self.db.query(BaboonMcpOauthState).one()
        self.assertEqual(estado.state_hash, hashlib.sha256(query["state"][0].encode()).hexdigest())
        self.assertNotIn(query["state"][0], estado.verifier_encrypted)
        self.assertEqual(estado.user_id, self.ana.id)

    def test_iniciar_exige_servidor_com_login_por_pessoa(self):
        servidor = self._salvar()
        self.assertEqual(self._status(lambda: self._iniciar(servidor)), 409)
        oauth = self._salvar(name="OAuth", auth_mode="oauth_user", auth=dict(self.AUTH))
        self.assertEqual(
            self._status(lambda: mcp_service.iniciar_login(self.db, self.ana, oauth.id, "javascript:alert(1)")), 422,
        )

    def test_concluir_troca_o_codigo_e_guarda_cifrado(self):
        servidor = self._servidor_oauth()
        query = self._iniciar(servidor)
        self.respostas_ponte["token"] = {
            "ok": True, "tokens_novos": {"access_token": "at-falso", "refresh_token": "rt-falso", "expires_at": 4102444800},
        }
        dados = mcp_service.concluir_login(self.db, self.ana, query["state"][0], "codigo-falso")
        self.assertEqual(dados["server_id"], servidor.id)
        pedido = self.pedidos[-1]
        self.assertEqual(pedido["config"]["op"], "token")
        self.assertEqual(pedido["config"]["redirect_uri"], self.RETORNO)
        self.assertEqual(pedido["credencial"]["code"], "codigo-falso")
        verificador = pedido["credencial"]["code_verifier"]
        desafio = query["code_challenge"][0]
        import base64
        esperado = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(desafio, esperado)
        token = self.db.query(BaboonMcpUserToken).one()
        self.assertEqual(token.user_id, self.ana.id)
        self.assertNotIn("at-falso", token.tokens_encrypted.split("::")[-1])
        self.assertEqual(self.db.query(BaboonMcpOauthState).count(), 0)
        # Uso único.
        self.assertEqual(
            self._status(lambda: mcp_service.concluir_login(self.db, self.ana, query["state"][0], "codigo-falso")), 400,
        )

    def test_estado_de_outra_pessoa_ou_vencido_e_recusado(self):
        servidor = self._servidor_oauth()
        query = self._iniciar(servidor)
        self.assertEqual(
            self._status(lambda: mcp_service.concluir_login(self.db, self.bruno, query["state"][0], "c")), 400,
        )
        estado = self.db.query(BaboonMcpOauthState).one()
        estado.expires_at = service._utcnow() - timedelta(seconds=1)
        self.db.commit()
        self.assertEqual(
            self._status(lambda: mcp_service.concluir_login(self.db, self.ana, query["state"][0], "c")), 400,
        )

    def test_conexoes_e_desconectar(self):
        servidor = self._servidor_oauth()
        self._salvar(name="Sem login")
        self.assertEqual(
            mcp_service.conexoes(self.db, self.ana),
            [{"server_id": servidor.id, "name": "Power BI", "connected": False, "expires_at": None}],
        )
        query = self._iniciar(servidor)
        self.respostas_ponte["token"] = {"ok": True, "tokens_novos": {"access_token": "at-falso"}}
        mcp_service.concluir_login(self.db, self.ana, query["state"][0], "c")
        self.assertTrue(mcp_service.conexoes(self.db, self.ana)[0]["connected"])
        self.assertFalse(mcp_service.conexoes(self.db, self.bruno)[0]["connected"])
        self.assertNotIn("at-falso", json.dumps(mcp_service.conexoes(self.db, self.ana), default=str))
        mcp_service.desconectar(self.db, self.ana, servidor.id)
        self.assertFalse(mcp_service.conexoes(self.db, self.ana)[0]["connected"])


class FerramentasNoAgenteTests(_ComPonte):
    def setUp(self):
        super().setUp()
        self.servidor = self._com_ferramentas(
            self._salvar(), {"listar_relatorios": "read", "apagar relatório": "act"},
        )
        self.chamadas_da_ia = []

    def _ligar(self, ferramentas, publicar=True, **extra):
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[],
            mcp_servers=[{"server_id": self.servidor.id, "tools": ferramentas}], **extra,
        )
        if publicar:
            service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def _ia_chama(self, argumentos):
        def responder(**kwargs):
            self.chamadas_da_ia.append(kwargs)
            spec = next(t for t in kwargs["tools"] if "listar" in t.name)
            saida = kwargs["executar"](spec.name, argumentos)
            return ai_provider.Answer(
                text=saida.text or saida.error or "", excerpts=[], cited_indexes=set(),
                model=kwargs["model"], tool_calls=1,
            )

        return mock.patch.object(service.ai_provider, "responder", responder)

    def test_ligar_valida_ferramentas(self):
        self.assertEqual(self._status(lambda: self._ligar(["nao_existe"])), 422)
        self.assertEqual(self._status(lambda: self._ligar([])), 422)
        self.assertEqual(
            self._status(lambda: service.salvar_assistente(
                self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
                instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[],
                mcp_servers=[{"server_id": 999, "tools": ["x"]}],
            )),
            422,
        )
        self._ligar(["listar_relatorios", "listar_relatorios"])
        dados = service.serializar_assistente_admin(self.db, self.assistente)
        self.assertEqual(dados["mcp_servers"], [{"server_id": self.servidor.id, "tools": ["listar_relatorios"]}])

    def test_versao_publicada_guarda_politicas(self):
        self._ligar(["apagar relatório", "listar_relatorios"])
        self.db.refresh(self.assistente)
        versao = self.db.get(service.BaboonAssistantRelease, self.assistente.published_release_id)
        self.assertEqual(
            versao.snapshot["mcp_servers"],
            [{
                "server_id": self.servidor.id,
                "tools": ["apagar relatório", "listar_relatorios"],
                "policies": {"apagar relatório": "act", "listar_relatorios": "read"},
            }],
        )

    def test_ia_ve_as_ferramentas_com_esquema(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "3 relatórios", "is_error": False}
        with self._ia_chama({"pasta": "Vendas"}):
            self._perguntar(self.ana)
        specs = {t.name: t for t in self.chamadas_da_ia[-1]["tools"]}
        listar = next(t for n, t in specs.items() if "listar" in n)
        self.assertEqual(listar.input_schema, FERRAMENTAS[0]["input_schema"])
        self.assertIn("Power BI", listar.description)
        for nome in specs:
            self.assertRegex(nome, r"^[A-Za-z0-9_-]{1,64}$")
        pedido = self.pedidos[-1]
        self.assertEqual(pedido["config"]["op"], "chamar")
        self.assertEqual(pedido["config"]["tool"], "listar_relatorios")
        self.assertEqual(pedido["config"]["arguments"], {"pasta": "Vendas"})
        self.assertFalse(pedido["age"])
        self.assertEqual(pedido["executor"]._permitidos, frozenset([base.MAQUINA]))
        # A etapa na aba Execuções sai do executor com o papel "mcp".
        self.assertEqual(pedido["executor"].papel, "mcp")
        self.assertIn("Power BI", pedido["funcao"])

    def test_politicas_off_read_act(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        kit = mcp_service.kit_do_agente(
            self.db, self.ana, service._config_publicada(self.db, self.assistente),
        )
        nomes = {funcao: nome for nome, (_, funcao) in kit.mapa.items()}
        self.assertEqual(kit.agem, {nomes["apagar relatório"]})
        # Hoje "off": some na hora, mesmo publicada como "read".
        self._salvar(server_id=self.servidor.id, tool_policies={"listar_relatorios": "off", "apagar relatório": "act"})
        kit = mcp_service.kit_do_agente(self.db, self.ana, service._config_publicada(self.db, self.assistente))
        self.assertEqual(sorted(f for _, f in kit.mapa.values()), ["apagar relatório"])

    def test_quem_conversa_ve_os_nomes_liberados_com_o_icone(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        self.servidor.icon = "data:image/png;base64,AAAA"
        self.db.commit()
        publico = service.serializar_assistente_publico(self.db, self.assistente, usuario=self.ana)
        grupo = next(g for g in publico["tool_groups"] if g["kind"] == "mcp")
        titulos = {t["name"]: t.get("title") or t["name"] for t in self.servidor.tools}
        self.assertEqual(grupo, {
            "kind": "mcp", "name": "Power BI", "icon": "data:image/png;base64,AAAA",
            "items": [titulos["apagar relatório"], titulos["listar_relatorios"]],
        })
        # Desligada hoje some da lista, mesmo publicada.
        self._salvar(server_id=self.servidor.id, tool_policies={"listar_relatorios": "off", "apagar relatório": "act"})
        publico = service.serializar_assistente_publico(self.db, self.assistente, usuario=self.ana)
        grupo = next(g for g in publico["tool_groups"] if g["kind"] == "mcp")
        self.assertEqual(grupo["items"], [titulos["apagar relatório"]])
        self._salvar(server_id=self.servidor.id, tool_policies={"listar_relatorios": "off", "apagar relatório": "off"})
        publico = service.serializar_assistente_publico(self.db, self.assistente, usuario=self.ana)
        self.assertNotIn("mcp", [g["kind"] for g in publico["tool_groups"]])

    def test_politica_mais_restrita_vale(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        # Publicada "act"; hoje "read": continua pedindo aprovação.
        self._salvar(server_id=self.servidor.id, tool_policies={"listar_relatorios": "act", "apagar relatório": "read"})
        kit = mcp_service.kit_do_agente(self.db, self.ana, service._config_publicada(self.db, self.assistente))
        agem = sorted(kit.mapa[n][1] for n in kit.agem)
        self.assertEqual(agem, ["apagar relatório", "listar_relatorios"])

    def test_resultado_com_erro_e_tokens_novos(self):
        self._ligar(["listar_relatorios"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "pasta não existe", "is_error": True}
        with self._ia_chama({}):
            resposta = self._perguntar(self.ana)
        self.assertIn("pasta não existe", resposta["message"]["content"])

    def test_imagem_da_ferramenta_aparece_na_resposta(self):
        self._ligar(["listar_relatorios"])
        imagem = "data:image/png;base64," + PNG_B64
        self.respostas_ponte["chamar"] = {
            "ok": True, "texto": "[imagem enviada ao chat]", "is_error": False,
            "imagens": [imagem, "data:image/png;base64,naoeimagem", 7],
        }
        with self._ia_chama({}):
            resposta = self._perguntar(self.ana)
        self.assertEqual(resposta["message"]["images"], [imagem])
        # O conteúdo da imagem nunca vai para o texto que a IA lê.
        self.assertNotIn(PNG_B64, resposta["message"]["content"])

    def _testar_rascunho(self):
        return service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
            question="Quantos dias de férias?", draft=True,
        )

    def test_ferramenta_que_pede_aprovacao_avisa_quem_configura(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "3 relatórios", "is_error": False}
        with self._ia_chama({}):
            resposta = self._testar_rascunho()
        avisos = " ".join(resposta["message"]["notices"])
        self.assertIn("apagar relatório", avisos)
        self.assertIn("Pode usar", avisos)
        self.assertNotIn("listar_relatorios", avisos)

    def test_quem_so_conversa_ve_aviso_sem_nomes_nem_como_mudar(self):
        self._ligar(["listar_relatorios", "apagar relatório"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "3 relatórios", "is_error": False}
        with self._ia_chama({}):
            resposta = self._perguntar(self.ana)
        avisos = " ".join(resposta["message"]["notices"])
        self.assertIn(service.AVISO_FERRAMENTAS_INDISPONIVEIS, avisos)
        self.assertNotIn("apagar relatório", avisos)
        self.assertNotIn("Pode usar", avisos)

    def test_aviso_de_aprovacao_tambem_vem_no_erro(self):
        self._ligar(["apagar relatório"])

        def responder(**kwargs):
            raise ai_provider.ProviderError("tempo_ia")

        with mock.patch.object(service.ai_provider, "responder", responder):
            with self.assertRaises(service.AssistantServiceError) as erro:
                self._testar_rascunho()
        self.assertIn("apagar relatório", erro.exception.message)
        self.assertIn("Pode usar", erro.exception.message)

    def test_erro_para_quem_so_conversa_nao_mostra_nomes(self):
        self._ligar(["apagar relatório"])

        def responder(**kwargs):
            raise ai_provider.ProviderError("tempo_ia")

        with mock.patch.object(service.ai_provider, "responder", responder):
            with self.assertRaises(service.AssistantServiceError) as erro:
                self._perguntar(self.ana)
        self.assertIn(service.AVISO_FERRAMENTAS_INDISPONIVEIS, erro.exception.message)
        self.assertNotIn("apagar relatório", erro.exception.message)
        self.assertNotIn("Pode usar", erro.exception.message)

    def test_sem_ferramenta_de_aprovacao_nao_avisa(self):
        self._ligar(["listar_relatorios"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "3 relatórios", "is_error": False}
        with self._ia_chama({}):
            resposta = self._perguntar(self.ana)
        self.assertFalse(any("Pode usar" in a for a in resposta["message"]["notices"]))

    def test_queda_numa_acao_para_a_pergunta(self):
        self._ligar(["listar_relatorios"])
        self.respostas_ponte["chamar"] = {"ok": False, "codigo": "acao_incerta", "mensagem": "caiu"}
        kit = mcp_service.kit_do_agente(self.db, self.ana, service._config_publicada(self.db, self.assistente))
        nome = next(iter(kit.mapa))
        with self.assertRaises(ai_provider.ProviderError) as erro:
            kit.executar(nome, {}, age=True)
        self.assertEqual(erro.exception.code, "acao_incerta")

    def test_maquinas_do_servidor_tem_preferencia(self):
        base.criar_maquina_ia(self.db, "ia-mcp")
        self._salvar(
            server_id=self.servidor.id, device_ids=["ia-mcp"],
            tool_policies={"listar_relatorios": "read", "apagar relatório": "act"},
        )
        self._ligar(["listar_relatorios"])
        self.respostas_ponte["chamar"] = {"ok": True, "texto": "ok", "is_error": False}
        with self._ia_chama({}):
            self._perguntar(self.ana)
        self.assertEqual(self.pedidos[-1]["executor"]._permitidos, frozenset(["ia-mcp"]))

    def test_login_por_pessoa_sem_conta_conectada(self):
        oauth = self._salvar(
            name="OAuth", auth_mode="oauth_user", auth=dict(LoginDaPessoaTests.AUTH),
        )
        oauth.tools = list(FERRAMENTAS)
        oauth.tool_policies = {"listar_relatorios": "read"}
        self.db.commit()
        self.servidor = oauth
        self._ligar(["listar_relatorios"])
        with self._ia_chama({}):
            resposta = self._perguntar(self.ana)
        self.assertIn("Contas conectadas", resposta["message"]["content"])
        self.assertEqual([p for p in self.pedidos if p["config"]["op"] == "chamar"], [])

    def test_login_por_pessoa_usa_e_renova_o_token(self):
        oauth = self._salvar(name="OAuth", auth_mode="oauth_user", auth=dict(LoginDaPessoaTests.AUTH))
        oauth.tools = list(FERRAMENTAS)
        oauth.tool_policies = {"listar_relatorios": "read"}
        self.db.add(BaboonMcpUserToken(
            server_id=oauth.id, user_id=self.ana.id,
            tokens_encrypted=base._cifrar(
                json.dumps({"access_token": "at-velho", "refresh_token": "rt-falso"}),
                f"mcp_token:{oauth.id}:{self.ana.id}",
            ),
        ))
        self.db.commit()
        self.servidor = oauth
        self._ligar(["listar_relatorios"])
        self.respostas_ponte["chamar"] = {
            "ok": True, "texto": "ok", "is_error": False,
            "tokens_novos": {"access_token": "at-novo", "refresh_token": "rt-novo"},
        }
        with self._ia_chama({}):
            self._perguntar(self.ana)
        self.assertEqual(self.pedidos[-1]["credencial"]["access_token"], "at-velho")
        token = self.db.query(BaboonMcpUserToken).filter_by(user_id=self.ana.id).one()
        aberto = json.loads(base._decifrar(token.tokens_encrypted, f"mcp_token:{oauth.id}:{self.ana.id}"))
        self.assertEqual(aberto["access_token"], "at-novo")

    def test_duplicar_copia_as_ferramentas(self):
        self._ligar(["listar_relatorios"])
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(
            service.serializar_assistente_admin(self.db, copia)["mcp_servers"],
            [{"server_id": self.servidor.id, "tools": ["listar_relatorios"]}],
        )

    def test_nome_da_ferramenta_e_seguro_e_unico(self):
        a = mcp_service.nome_da_ferramenta(7, "apagar relatório")
        b = mcp_service.nome_da_ferramenta(7, "apagar relatorio")
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^[A-Za-z0-9_-]{1,64}$")
        self.assertEqual(mcp_service.nome_da_ferramenta(7, "listar"), "mcp_7_listar")
        longo = mcp_service.nome_da_ferramenta(7, "x" * 200)
        self.assertLessEqual(len(longo), 64)


if __name__ == "__main__":
    unittest.main()
