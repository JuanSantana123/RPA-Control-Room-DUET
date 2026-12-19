"""Permissões separadas de ferramentas e conexões de IA.

- AITools:view/create/manage: Fontes, Servidores MCP e Leitores de PDF.
  create mexe só no que a própria pessoa criou.
- AIConnections:view/manage: Provedores e Bancos de vetores.
- Assistants:manage continua podendo tudo: ninguém perde acesso.
- Item em uso por um agente no ar só muda com manage, porque a
  configuração da Fonte e o servidor MCP valem na hora.

Tudo por HTTP, com SQLite em memória e valores falsos.
"""

import unittest
from unittest import mock

import test_baboon_assistant_runs_api as apoio

from baboon import assistants_service as service
from baboon import source_errors
from models import (
    BaboonAssistantRelease,
    BaboonAssistantRunStep,
    BaboonMcpServer,
    BaboonPdfReaderPackage,
    BaboonSource,
    BaboonVectorStore,
    VaultCredential,
)

ADMIN = f"{apoio.PREFIXO}/admin"
FALTA = 999999

# (método, caminho, corpo). O id não existe: 404 ou 422 quer dizer que a
# permissão deixou passar; 403 quer dizer que barrou.
LER_FERRAMENTAS = [
    ("GET", "/sources", None),
    ("GET", f"/sources/{FALTA}/versions", None),
    ("GET", "/mcp-servers", None),
    ("GET", "/pdf-readers", None),
]
CRIAR_FERRAMENTAS = [
    ("POST", "/sources", {}),
    ("PUT", f"/sources/{FALTA}", {"name": "x"}),
    ("DELETE", f"/sources/{FALTA}", None),
    ("POST", f"/sources/{FALTA}/versions", None),
    ("POST", f"/sources/{FALTA}/test", {"question": "oi"}),
    ("POST", "/mcp-servers", {}),
    ("PUT", f"/mcp-servers/{FALTA}", {"name": "x", "transport": "stdio", "command": "x"}),
    ("DELETE", f"/mcp-servers/{FALTA}", None),
    ("POST", f"/mcp-servers/{FALTA}/test", {}),
    ("POST", "/mcp-discover", {}),
    ("POST", "/pdf-readers", None),
    ("DELETE", f"/pdf-readers/{FALTA}", None),
    ("POST", f"/pdf-readers/{FALTA}/test", None),
    ("GET", "/ai-device-options", None),
    ("GET", f"/run-steps/{FALTA}/error", None),
]
LER_CONEXOES = [
    ("GET", "/providers", None),
    ("GET", "/provider-templates", None),
    ("GET", "/vector-stores", None),
    ("GET", "/vector-store-templates", None),
]
GERENCIAR_CONEXOES = [
    ("POST", "/providers", {}),
    ("PUT", f"/providers/{FALTA}", {}),
    ("DELETE", f"/providers/{FALTA}", None),
    ("POST", f"/providers/{FALTA}/test", None),
    ("POST", f"/providers/{FALTA}/models/fetch", None),
    ("POST", "/vector-stores", {}),
    ("PUT", f"/vector-stores/{FALTA}", {}),
    ("DELETE", f"/vector-stores/{FALTA}", None),
    ("POST", f"/vector-stores/{FALTA}/test", None),
    ("GET", "/global-variables", None),
]
CREDENCIAIS = [("GET", "/vault-credentials", None)]
SO_AGENTES = [
    ("GET", "/settings", None),
    ("PUT", "/settings", {}),
    ("PUT", "/settings/new-screens", {}),
    ("POST", "/settings/affected-agents", {}),
    ("PUT", f"/assistants/{FALTA}/publication", {}),
    ("DELETE", f"/assistants/{FALTA}", None),
    ("POST", "/folders", {}),
]


class AiPermissionsTests(unittest.TestCase):
    _api = apoio.AssistantRunsApiTests
    _base = _api._base
    setUp_base = _api.setUp_base
    tearDown_base = _api.tearDown_base
    _status = _api._status
    _role = _api._role
    _user = _api._user
    _como = _api._como
    _run = _api._run
    _etapa = _api._etapa

    def setUp(self):
        self._api.setUp(self)
        rotas = mock.patch.object(service, "opcoes_de_credencial", return_value=[])
        rotas.start()
        self.addCleanup(rotas.stop)
        variaveis = mock.patch.object(service, "opcoes_de_variavel", return_value=[])
        variaveis.start()
        self.addCleanup(variaveis.stop)

    def _com(self, nome, *permissoes):
        return self._user(nome, self._role(f"Perfil {nome}", list(permissoes)))

    def _status_http(self, usuario, rota):
        metodo, caminho, corpo = rota
        return self._como(usuario).request(metodo, ADMIN + caminho, json=corpo).status_code

    def _confere(self, usuario, liberadas, barradas):
        for rota in liberadas:
            with self.subTest(liberada=rota[:2]):
                self.assertNotIn(self._status_http(usuario, rota), (401, 403, 500))
        for rota in barradas:
            with self.subTest(barrada=rota[:2]):
                self.assertEqual(self._status_http(usuario, rota), 403)

    def _fonte(self, dono, nome):
        return service.salvar_fonte(
            self.db, dono, source_id=None, name=nome, description=None, config={}, vault_credential_id=None,
        )

    def _servidor(self, dono, nome):
        linha = BaboonMcpServer(
            name=nome, transport="stdio", command="python", args=[], env={}, headers={}, auth_mode="none",
            auth={}, secret_env={}, timeout_seconds=60, tools=[], tool_policies={},
            created_at=service._utcnow(), updated_at=service._utcnow(), created_by_user_id=dono.id,
        )
        self.db.add(linha)
        self.db.commit()
        return linha

    def _leitor(self, dono, nome, sha):
        linha = BaboonPdfReaderPackage(
            name=nome, sha256=sha * 64, size_bytes=1, created_at=service._utcnow(),
            created_by_user_id=dono.id, created_by_username=dono.username,
        )
        self.db.add(linha)
        self.db.commit()
        return linha

    def _por_no_ar(self, **itens):
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        versao.snapshot = {**versao.snapshot, **itens}
        self.db.commit()

    # ---------------------------------------------------- por permissão

    def test_so_ver_ferramentas_nao_muda_nada(self):
        self._confere(
            self._com("so_ve", ("AITools", "view")),
            LER_FERRAMENTAS,
            CRIAR_FERRAMENTAS + LER_CONEXOES + GERENCIAR_CONEXOES + CREDENCIAIS + SO_AGENTES,
        )

    def test_criar_ferramentas_tambem_ve_e_nao_abre_conexoes(self):
        self._confere(
            self._com("dev", ("AITools", "create")),
            LER_FERRAMENTAS + CRIAR_FERRAMENTAS + CREDENCIAIS,
            LER_CONEXOES + GERENCIAR_CONEXOES + SO_AGENTES,
        )

    def test_gerenciar_ferramentas_inclui_ver_e_criar(self):
        self._confere(
            self._com("chefe", ("AITools", "manage")),
            LER_FERRAMENTAS + CRIAR_FERRAMENTAS + CREDENCIAIS,
            LER_CONEXOES + GERENCIAR_CONEXOES + SO_AGENTES,
        )

    def test_ver_conexoes_nao_muda_nada(self):
        self._confere(
            self._com("ve_conexao", ("AIConnections", "view")),
            LER_CONEXOES,
            GERENCIAR_CONEXOES + LER_FERRAMENTAS + CRIAR_FERRAMENTAS + CREDENCIAIS + SO_AGENTES,
        )

    def test_gerenciar_conexoes_nao_abre_ferramentas(self):
        self._confere(
            self._com("conexoes", ("AIConnections", "manage")),
            LER_CONEXOES + GERENCIAR_CONEXOES + CREDENCIAIS,
            LER_FERRAMENTAS + CRIAR_FERRAMENTAS + SO_AGENTES,
        )

    def test_quem_gerencia_agentes_continua_podendo_tudo(self):
        self._confere(
            self._com("ti", ("Assistants", "manage")),
            LER_FERRAMENTAS + CRIAR_FERRAMENTAS + LER_CONEXOES + GERENCIAR_CONEXOES + CREDENCIAIS + SO_AGENTES,
            [],
        )

    def test_criar_agentes_sozinho_continua_sem_ferramentas_nem_conexoes(self):
        self._confere(
            self.carla, [("GET", "/ai-device-options", None)],
            LER_FERRAMENTAS + LER_CONEXOES + GERENCIAR_CONEXOES + CREDENCIAIS + SO_AGENTES
            + [r for r in CRIAR_FERRAMENTAS if r[1] != "/ai-device-options"],
        )

    def test_as_novas_permissoes_abrem_as_chaves_das_telas(self):
        for numero, permissao in enumerate(
            [("AITools", "view"), ("AITools", "create"), ("AITools", "manage"),
             ("AIConnections", "view"), ("AIConnections", "manage")]
        ):
            with self.subTest(permissao=permissao):
                usuario = self._com(f"telas{numero}", permissao)
                self.assertEqual(self._como(usuario).get(f"{apoio.PREFIXO}/ui-flags").status_code, 200)
                # Não viram acesso às conversas, bases nem execuções dos outros.
                self.assertEqual(self._como(usuario).get(f"{apoio.PREFIXO}/runs").status_code, 403)

    def test_conectar_a_propria_conta_mcp_para_testar(self):
        caminho = f"{apoio.PREFIXO}/mcp/connections"
        self.assertEqual(self._como(self._com("dev", ("AITools", "create"))).get(caminho).status_code, 200)
        self.assertEqual(self._como(self._com("ve", ("AITools", "view"))).get(caminho).status_code, 403)

    # ------------------------------------------------------------- dono

    def test_dev_mexe_so_no_que_criou(self):
        dev = self._com("dev", ("AITools", "create"))
        outro = self._com("outro", ("AITools", "create"))
        chefe = self._com("chefe", ("AITools", "manage"))
        casos = [
            (f"/sources/{self._fonte(dev, 'Do dev').id}", {"name": "Do dev"}),
            (f"/mcp-servers/{self._servidor(dev, 'MCP do dev').id}",
             {"name": "MCP do dev", "transport": "stdio", "command": "python"}),
        ]
        for caminho, corpo in casos:
            with self.subTest(caminho=caminho):
                editar = ("PUT", caminho, corpo)
                self.assertEqual(self._status_http(outro, editar), 403)
                self.assertEqual(self._status_http(outro, ("DELETE", caminho, None)), 403)
                self.assertEqual(self._status_http(outro, ("POST", f"{caminho}/test", {"question": "oi"})), 403)
                self.assertEqual(self._status_http(dev, editar), 200)
                self.assertEqual(self._status_http(chefe, editar), 200)
                self.assertEqual(self._status_http(dev, ("DELETE", caminho, None)), 200)

    def test_versao_nova_da_fonte_so_do_dono(self):
        dev = self._com("dev", ("AITools", "create"))
        outro = self._com("outro", ("AITools", "create"))
        caminho = f"{ADMIN}/sources/{self._fonte(dev, 'Do dev').id}/versions"
        arquivo = {"file": ("f.zip", b"nao e zip")}
        self.assertEqual(self._como(outro).post(caminho, files=arquivo).status_code, 403)
        self.assertEqual(self._como(dev).post(caminho, files=arquivo).status_code, 422)

    def test_leitor_de_pdf_so_do_dono(self):
        dev = self._com("dev", ("AITools", "create"))
        outro = self._com("outro", ("AITools", "create"))
        caminho = f"/pdf-readers/{self._leitor(dev, 'Leitor do dev', 'a').id}"
        pdf = {"file": ("a.pdf", b"nao e pdf")}
        self.assertEqual(self._status_http(outro, ("DELETE", caminho, None)), 403)
        self.assertEqual(self._como(outro).post(f"{ADMIN}{caminho}/test", files=pdf).status_code, 403)
        self.assertEqual(self._como(dev).post(f"{ADMIN}{caminho}/test", files=pdf).status_code, 422)
        self.assertEqual(self._status_http(dev, ("DELETE", caminho, None)), 200)

    def test_item_sem_dono_so_com_gerenciar(self):
        dev = self._com("dev", ("AITools", "create"))
        fonte = self._fonte(dev, "Sem dono")
        self.db.get(BaboonSource, fonte.id).created_by_user_id = None
        self.db.commit()
        editar = ("PUT", f"/sources/{fonte.id}", {"name": "Sem dono"})
        self.assertEqual(self._status_http(dev, editar), 403)
        self.assertEqual(self._status_http(self._com("chefe", ("AITools", "manage")), editar), 200)

    def test_a_tela_recebe_o_que_cada_pessoa_pode_editar(self):
        dev = self._com("dev", ("AITools", "create"))
        ve = self._com("ve", ("AITools", "view"))
        chefe = self._com("chefe", ("AITools", "manage"))
        self._fonte(dev, "Do dev")
        self._servidor(dev, "MCP do dev")
        self._servidor(self.admin, "MCP da TI")
        self._leitor(dev, "Leitor do dev", "a")
        self._leitor(self.admin, "Leitor da TI", "b")
        esperado = {
            "/sources": {"Do dev": True, "Pasta RH": False},
            "/mcp-servers": {"MCP do dev": True, "MCP da TI": False},
            "/pdf-readers": {"Leitor do dev": True, "Leitor da TI": False},
        }
        for caminho, do_dev in esperado.items():
            for usuario, certo in (
                (dev, do_dev), (ve, dict.fromkeys(do_dev, False)), (chefe, dict.fromkeys(do_dev, True)),
                (self.admin, dict.fromkeys(do_dev, True)),
            ):
                with self.subTest(caminho=caminho, usuario=usuario.username):
                    itens = self._como(usuario).get(ADMIN + caminho).json()
                    self.assertEqual({i["name"]: i["can_edit"] for i in itens if i["name"] in do_dev}, certo)

    # ------------------------------------------------------------ no ar

    def test_fonte_no_ar_so_muda_com_gerenciar(self):
        dev = self._com("dev", ("AITools", "create"))
        fonte = self._fonte(dev, "Do dev")
        editar = ("PUT", f"/sources/{fonte.id}", {"name": "Do dev", "config": {"pasta": "outra"}})
        self._por_no_ar(sources=[{"source_id": fonte.id, "version_id": 1, "acting_tools": []}])
        resposta = self._como(dev).put(ADMIN + editar[1], json=editar[2])
        self.assertEqual(resposta.status_code, 409)
        self.assertIn(self.assistente.name, resposta.json()["detail"])
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonSource, fonte.id).config_json, "{}")
        # A versão do código fica presa na publicação: enviar outra não muda o que está no ar.
        versao = self._como(dev).post(f"{ADMIN}/sources/{fonte.id}/versions", files={"file": ("f.zip", b"x")})
        self.assertEqual(versao.status_code, 422)
        self.assertEqual(self._status_http(self._com("chefe", ("AITools", "manage")), editar), 200)

    def test_servidor_mcp_no_ar_so_muda_com_gerenciar(self):
        dev = self._com("dev", ("AITools", "create"))
        servidor = self._servidor(dev, "MCP do dev")
        corpo = {"name": "MCP do dev", "transport": "stdio", "command": "outro"}
        caminho = f"{ADMIN}/mcp-servers/{servidor.id}"
        self._por_no_ar(mcp_servers=[{"server_id": servidor.id, "tools": [], "policies": {}}])
        resposta = self._como(dev).put(caminho, json=corpo)
        self.assertEqual(resposta.status_code, 409)
        self.assertIn(self.assistente.name, resposta.json()["detail"])
        self.db.expire_all()
        self.assertEqual(self.db.get(BaboonMcpServer, servidor.id).command, "python")
        chefe = self._com("chefe", ("AITools", "manage"))
        self.assertEqual(self._como(chefe).put(caminho, json=corpo).status_code, 200)

    # ------------------------------------------------- detalhes do erro

    def test_detalhes_do_erro_so_do_teste_que_a_pessoa_fez(self):
        dev = self._com("dev", ("AITools", "create"))
        outro = self._com("outro", ("AITools", "create"))
        chefe = self._com("chefe", ("AITools", "manage"))
        etapa = BaboonAssistantRunStep(
            run_id=None, position=1, kind="fonte", name="Do dev", status="falhou", started_at=service._utcnow(),
        )
        self.db.add(etapa)
        self.db.commit()
        service.registrar_auditoria(
            self.db, event="source.test", outcome="error", message="Teste de fonte.", actor=dev,
            detail=f"buscar: execucao; etapa {etapa.id}",
        )
        self.db.commit()
        caminho = f"/run-steps/{etapa.id}/error"
        with mock.patch.object(source_errors, "tem_detalhe", return_value=False):
            # 409: passou da permissão e a etapa não tem texto para buscar.
            self.assertEqual(self._status_http(dev, ("GET", caminho, None)), 409)
            self.assertEqual(self._status_http(self.admin, ("GET", caminho, None)), 409)
            self.assertEqual(self._status_http(chefe, ("GET", caminho, None)), 409)
            self.assertEqual(self._status_http(outro, ("GET", caminho, None)), 404)
            # Numa conversa o erro pode trazer dados de quem perguntou.
            etapa.run_id = self._run(self.ana, status="falhou", minutos=1).id
            self.db.commit()
            for usuario, certo in ((dev, 404), (chefe, 404), (self.admin, 409)):
                self.assertEqual(self._status_http(usuario, ("GET", caminho, None)), certo)

    # --------------------------------------------------------- conexões

    def test_quem_so_ve_conexoes_nao_recebe_dados_da_credencial(self):
        agora = service._utcnow()
        credencial = VaultCredential(
            name="Chave da IA", scope="automation", credential_type="custom", created_at=agora, updated_at=agora,
        )
        self.db.add(credencial)
        self.db.flush()
        self.provedor.vault_credential_id = credencial.id
        self.provedor.vault_field_name = "campo-que-nao-existe"
        self.db.add(
            BaboonVectorStore(
                name="Qdrant falso", kind="http", base_url="https://vetores.exemplo.invalid",
                vault_credential_id=credencial.id, vault_field_name="chave",
            )
        )
        self.db.commit()
        ve = self._com("ve", ("AIConnections", "view"))
        mexe = self._com("mexe", ("AIConnections", "manage"))
        for lista in ("providers", "vector-stores"):
            with self.subTest(lista=lista):
                [visto] = [i for i in self._como(ve).get(f"{ADMIN}/{lista}").json() if i["has_api_key"]]
                [inteiro] = [i for i in self._como(mexe).get(f"{ADMIN}/{lista}").json() if i["has_api_key"]]
                self.assertEqual(inteiro["vault_credential_name"], "Chave da IA")
                for campo in ("vault_credential_id", "vault_credential_name", "vault_field_name", "config_error"):
                    self.assertIsNone(visto.get(campo))


if __name__ == "__main__":
    unittest.main()
