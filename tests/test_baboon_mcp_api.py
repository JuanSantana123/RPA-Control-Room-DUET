"""Rotas dos servidores MCP de fora (E4).

- Cadastro, teste e descoberta do login: só quem gerencia os Agentes.
- Contas conectadas (login por pessoa): qualquer pessoa com acesso aos
  Agentes, e cada uma só vê e mexe na própria conta.
- Nenhuma resposta leva token, segredo do Vault ou o verificador PKCE.

Banco SQLite em memória compartilhado entre threads e ponte falsa:
nada sai para a rede.
"""

from unittest import mock
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient

import test_baboon_assistants as base
import test_baboon_knowledge_api as kb_api
import test_baboon_mcp as mcp

from api import baboon_assistants as api
from models import BaboonAssistantFavorite, BaboonMcpUserToken

PREFIXO = "/baboon/assistants"
TOKEN_FALSO = "tk-pessoa-falso-99"


class _Api(mcp._ComPonte):
    def setUp(self):
        engine = mock.patch.object(base, "create_engine", kb_api._engine_compartilhado)
        engine.start()
        self.addCleanup(engine.stop)
        super().setUp()
        BaboonAssistantFavorite.__table__.create(self.engine)
        self.sem_acesso = self._user("zeca", self._role("Outros", [("Robots", "read")]))
        app = FastAPI()
        app.include_router(api.router)
        app.dependency_overrides[api.get_db] = lambda: self.db
        self.quem = {"usuario": self.admin}
        app.dependency_overrides[api.get_usuario_atual] = lambda: self.quem["usuario"]
        self.cliente = TestClient(app)
        self.cliente.__enter__()
        self.addCleanup(self.cliente.__exit__, None, None, None)

    def _como(self, usuario):
        self.quem["usuario"] = usuario
        return self.cliente

    def _novo(self, **campos):
        dados = {"name": "Power BI", "transport": "http", "url": "https://mcp.exemplo.test/mcp"}
        dados.update(campos)
        return self._como(self.admin).post(f"{PREFIXO}/admin/mcp-servers", json=dados)


class CadastroApiTests(_Api):
    def test_crud_pela_rota(self):
        criado = self._novo()
        self.assertEqual(criado.status_code, 201, criado.text)
        item = criado.json()
        self.assertEqual(item["transport"], "http")
        self.assertEqual(item["tools"], [])
        lista = self._como(self.admin).get(f"{PREFIXO}/admin/mcp-servers")
        self.assertEqual([s["name"] for s in lista.json()], ["Power BI"])
        editado = self._como(self.admin).put(
            f"{PREFIXO}/admin/mcp-servers/{item['id']}",
            json={"name": "Power BI RH", "transport": "http", "url": "https://mcp.exemplo.test/mcp"},
        )
        self.assertEqual(editado.status_code, 200, editado.text)
        self.assertEqual(editado.json()["name"], "Power BI RH")
        apagado = self._como(self.admin).delete(f"{PREFIXO}/admin/mcp-servers/{item['id']}")
        self.assertEqual(apagado.status_code, 200, apagado.text)
        self.assertEqual(self._como(self.admin).get(f"{PREFIXO}/admin/mcp-servers").json(), [])

    def test_erro_de_validacao_vira_mensagem(self):
        resposta = self._novo(url="javascript:alert(1)")
        self.assertEqual(resposta.status_code, 422, resposta.text)
        self.assertNotIn("Traceback", resposta.text)

    def test_quem_nao_gerencia_nao_mexe(self):
        self.assertEqual(self._como(self.ana).get(f"{PREFIXO}/admin/mcp-servers").status_code, 403)
        self.assertEqual(self._como(self.carla).post(
            f"{PREFIXO}/admin/mcp-servers", json={"name": "x", "transport": "http", "url": "https://x.test"},
        ).status_code, 403)
        self.assertEqual(self._como(self.ana).post(
            f"{PREFIXO}/admin/mcp-discover", json={"url": "https://x.test"},
        ).status_code, 403)

    def test_testar_pela_rota_le_as_ferramentas(self):
        item = self._novo().json()
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2026-07-28", "tools": mcp.FERRAMENTAS, "server_info": {},
        }
        resposta = self._como(self.admin).post(f"{PREFIXO}/admin/mcp-servers/{item['id']}/test", json={})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertTrue(resposta.json()["ok"])
        self.assertEqual(resposta.json()["tools_count"], len(mcp.FERRAMENTAS))
        servidor = self._como(self.admin).get(f"{PREFIXO}/admin/mcp-servers").json()[0]
        self.assertEqual(len(servidor["tools"]), len(mcp.FERRAMENTAS))
        self.assertTrue(all(t["policy"] == "act" for t in servidor["tools"]))

    def test_testar_com_falha_responde_200_com_ok_falso(self):
        item = self._novo().json()
        self.respostas_ponte["listar"] = {"ok": False, "codigo": "sem_conexao", "mensagem": "x"}
        resposta = self._como(self.admin).post(f"{PREFIXO}/admin/mcp-servers/{item['id']}/test", json={})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertFalse(resposta.json()["ok"])

    def test_descobrir_pela_rota(self):
        self.respostas_ponte["descobrir"] = {
            "ok": True, "authorization_endpoint": "https://login.test/authorize",
            "token_endpoint": "https://login.test/token", "registration_endpoint": None,
            "scopes_supported": ["a"], "resource": "https://mcp.exemplo.test/mcp", "pkce_s256": True,
        }
        resposta = self._como(self.admin).post(
            f"{PREFIXO}/admin/mcp-discover", json={"url": "https://mcp.exemplo.test/mcp"},
        )
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual(resposta.json()["token_endpoint"], "https://login.test/token")


class AgenteComMcpApiTests(_Api):
    def test_salvar_agente_com_ferramentas_e_manter_quando_nao_vem(self):
        item = self._novo().json()
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2026-07-28", "tools": mcp.FERRAMENTAS, "server_info": {},
        }
        self._como(self.admin).post(f"{PREFIXO}/admin/mcp-servers/{item['id']}/test", json={})
        ferramenta = mcp.FERRAMENTAS[0]["name"]
        agente = self.assistente.id
        atual = self._como(self.admin).get(f"{PREFIXO}/admin/assistants").json()
        dados = next(a for a in atual if a["id"] == agente)
        corpo = {k: dados[k] for k in ("name", "description", "instructions", "provider_id", "role_ids", "source_ids")}
        corpo["mcp_servers"] = [{"server_id": item["id"], "tools": [ferramenta]}]
        salvo = self._como(self.admin).put(f"{PREFIXO}/admin/assistants/{agente}", json=corpo)
        self.assertEqual(salvo.status_code, 200, salvo.text)
        self.assertEqual(salvo.json()["mcp_servers"], [{"server_id": item["id"], "tools": [ferramenta]}])
        corpo.pop("mcp_servers")
        de_novo = self._como(self.admin).put(f"{PREFIXO}/admin/assistants/{agente}", json=corpo)
        self.assertEqual(de_novo.status_code, 200, de_novo.text)
        self.assertEqual(de_novo.json()["mcp_servers"], [{"server_id": item["id"], "tools": [ferramenta]}])
        usado = self._como(self.admin).get(f"{PREFIXO}/admin/mcp-servers").json()[0]["used_by"]
        self.assertEqual([a["id"] for a in usado], [agente])

    def test_quem_cria_lista_opcoes_sem_configuracao(self):
        item = self._novo(env={"NIVEL": "debug"}).json()
        self.respostas_ponte["listar"] = {
            "ok": True, "protocol_version": "2026-07-28", "tools": mcp.FERRAMENTAS, "server_info": {},
        }
        self._como(self.admin).post(f"{PREFIXO}/admin/mcp-servers/{item['id']}/test", json={})
        resposta = self._como(self.carla).get(f"{PREFIXO}/admin/mcp-server-options")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        opcao = resposta.json()[0]
        self.assertEqual(set(opcao), {"id", "name", "description", "transport", "auth_mode", "tools"})
        self.assertEqual([t["name"] for t in opcao["tools"]], [t["name"] for t in mcp.FERRAMENTAS])
        self.assertNotIn("debug", resposta.text)
        self.assertEqual(self._como(self.ana).get(f"{PREFIXO}/admin/mcp-server-options").status_code, 403)


class ContasConectadasApiTests(_Api):
    AUTH = mcp.LoginDaPessoaTests.AUTH
    RETORNO = mcp.LoginDaPessoaTests.RETORNO

    def _servidor_oauth(self, **auth):
        resposta = self._novo(auth_mode="oauth_user", auth={**self.AUTH, **auth})
        self.assertEqual(resposta.status_code, 201, resposta.text)
        return resposta.json()

    def _conectar(self, servidor, usuario):
        resposta = self._como(usuario).post(
            f"{PREFIXO}/mcp/servers/{servidor['id']}/connect", json={"redirect_uri": self.RETORNO},
        )
        self.assertEqual(resposta.status_code, 200, resposta.text)
        return parse_qs(urlsplit(resposta.json()["authorization_url"]).query)

    def test_fluxo_completo_sem_vazar_token(self):
        servidor = self._servidor_oauth()
        lista = self._como(self.ana).get(f"{PREFIXO}/mcp/connections")
        self.assertEqual(lista.status_code, 200, lista.text)
        self.assertEqual(lista.json(), [
            {"server_id": servidor["id"], "name": "Power BI", "connected": False, "expires_at": None},
        ])
        query = self._conectar(servidor, self.ana)
        self.respostas_ponte["token"] = {
            "ok": True, "tokens_novos": {"access_token": TOKEN_FALSO, "refresh_token": "rf-falso", "expires_in": 3600},
        }
        concluido = self._como(self.ana).post(
            f"{PREFIXO}/mcp/oauth/complete", json={"state": query["state"][0], "code": "codigo-falso"},
        )
        self.assertEqual(concluido.status_code, 200, concluido.text)
        self.assertEqual(concluido.json(), {"server_id": servidor["id"], "name": "Power BI", "connected": True})
        lista = self._como(self.ana).get(f"{PREFIXO}/mcp/connections")
        self.assertTrue(lista.json()[0]["connected"])
        self.assertNotIn(TOKEN_FALSO, lista.text)
        self.assertNotIn(TOKEN_FALSO, concluido.text)
        # Outra pessoa não vê a conta da Ana como sua.
        self.assertFalse(self._como(self.bruno).get(f"{PREFIXO}/mcp/connections").json()[0]["connected"])
        saiu = self._como(self.ana).delete(f"{PREFIXO}/mcp/servers/{servidor['id']}/connection")
        self.assertEqual(saiu.status_code, 200, saiu.text)
        self.assertEqual(self.db.query(BaboonMcpUserToken).count(), 0)

    def test_estado_de_outra_pessoa_e_recusado(self):
        servidor = self._servidor_oauth()
        query = self._conectar(servidor, self.ana)
        resposta = self._como(self.bruno).post(
            f"{PREFIXO}/mcp/oauth/complete", json={"state": query["state"][0], "code": "codigo-falso"},
        )
        self.assertEqual(resposta.status_code, 400, resposta.text)

    def test_retorno_configurado_pelo_admin_vence_o_do_navegador(self):
        fixo = "https://lion.empresa.test/agents/mcp/callback"
        servidor = self._servidor_oauth(redirect_uri=fixo)
        query = self._conectar(servidor, self.ana)
        self.assertEqual(query["redirect_uri"], [fixo])

    def test_sem_acesso_aos_agentes_nao_conecta(self):
        servidor = self._servidor_oauth()
        cliente = self._como(self.sem_acesso)
        self.assertEqual(cliente.get(f"{PREFIXO}/mcp/connections").status_code, 403)
        self.assertEqual(cliente.post(
            f"{PREFIXO}/mcp/servers/{servidor['id']}/connect", json={"redirect_uri": self.RETORNO},
        ).status_code, 403)
