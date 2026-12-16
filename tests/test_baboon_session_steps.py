"""Passos livres no molde de sessão e o molde pronto da API de Agents.

O provedor falso segue o formato publicado em developers.openai.com e é
rígido de propósito: recusa parâmetro desconhecido e joga fora os
eventos que saem quando ninguém está ouvindo. Nada aqui chama um
provedor real e nenhum valor vem do ambiente da máquina.
"""

import base64
import json
import unittest
from unittest import mock

import httpx2

from baboon import ai_provider
from baboon import provider_session as sessao
from baboon import provider_template as moldes

BASE = "https://api.exemplo/v1"
CHAVE = "sk-teste-falsa-123"
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"1" * 32).decode()
RAIZ = {"id": "turn_1", "subagent_id": None}
SITE = {"type": "computer_use_approval_request", "request_id": "req_1", "turn_id": "turn_1",
        "request": {"type": "browser_origin_access", "origin": "https://loja.exemplo", "reason": "Abrir a loja"}}
LOGIN = {"type": "computer_use_approval_request", "request_id": "req_2", "turn_id": "turn_1",
         "request": {"type": "browser_authentication", "credential_origin": "https://loja.exemplo",
                     "fields": [], "options": [], "reason": "Entrar na conta"}}


def delta(texto):
    return {"type": "agent.session.turn.output_text.delta", "delta": texto}


def pronto(texto):
    return {"type": "agent.session.turn.output_text.done", "text": texto}


def fim(turno=None):
    return {"type": "agent.session.turn.completed", "turn": turno or RAIZ}


def tela(imagem=JPEG):
    return {"type": "agent.session.turn.item.done", "item": {
        "type": "computer_use_call", "output": {"type": "computer_screenshot", "image_url": imagem}}}


class _Fluxo(httpx2.SyncByteStream):
    """Entrega os eventos só quando alguém lê, como uma conexão aberta."""

    def __init__(self, provedor, inicio):
        self.provedor, self.fila = provedor, list(inicio)

    def __iter__(self):
        while self.fila:
            yield b"data: " + json.dumps(self.fila.pop(0)).encode() + b"\n\n"

    def close(self):
        if self.provedor.ouvinte is self:
            self.provedor.ouvinte = None


class AgentsFalso:
    """`roteiro`: uma lista por mensagem aceita. Cada item é um evento ou
    ("acao", [required_actions]), que vira requires_action sem campos."""

    def __init__(self, roteiro, *, repetir=False):
        self.roteiro = [list(r) for r in roteiro]
        self.repetir = repetir
        self.acoes = []
        self.historico, self.pedidos = [], []
        self.ouvinte = None
        self.numero = 0

    def transporte(self):
        return httpx2.MockTransport(self)

    def corpos(self):
        return [json.loads(p.content) for p in self.pedidos if p.content]

    def caminhos(self):
        return [(p.method, p.url.raw_path.decode()) for p in self.pedidos]

    def enviados(self):
        return [c["events"][0] for c in self.corpos() if "events" in c]

    @staticmethod
    def recusar(mensagem):
        return httpx2.Response(400, json={"error": {"message": mensagem}})

    def __call__(self, pedido):
        self.pedidos.append(pedido)
        caminho = pedido.url.raw_path.decode()
        if pedido.headers.get("openai-beta") != "agents=v1":
            return self.recusar("Missing beta header.")
        if caminho == "/v1/agents/sessions" and pedido.method == "POST":
            corpo = json.loads(pedido.content)
            for campo in corpo:
                if campo not in {"agent", "environment", "expires_after", "input", "stream"}:
                    return self.recusar(f"Unknown parameter: '{campo}'.")
            for campo in corpo["agent"]:
                if campo not in {"model", "instructions", "tools"}:
                    return self.recusar(f"Unknown parameter: 'agent.{campo}'.")
            return httpx2.Response(200, json={"id": "asess_1"})
        if caminho == "/v1/agents/sessions/asess_1":
            if pedido.method == "DELETE":
                return httpx2.Response(200, json={"deleted": True})
            return httpx2.Response(200, json={"id": "asess_1", "required_actions": self.acoes})
        if caminho == "/v1/agents/sessions/asess_1/events?stream=true" and pedido.method == "GET":
            self.ouvinte = _Fluxo(self, self.historico if self.repetir else [])
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=self.ouvinte)
        if caminho == "/v1/agents/sessions/asess_1/events" and pedido.method == "POST":
            return self.receber(json.loads(pedido.content)["events"][0])
        return httpx2.Response(404, json={"error": {"message": "not found"}})

    def receber(self, evento):
        if evento["type"] == "agent.session.input.message":
            parte = evento["input"][0]
            if parte["role"] != "user" or parte["content"][0]["type"] != "input_text":
                return self.recusar("Invalid input.")
        elif evento["type"] == "agent.session.input.computer_use_approval_request_result":
            acao = next((a for a in self.acoes if a["request_id"] == evento["request_id"]), None)
            resposta = evento["response"]
            if acao is None or resposta["type"] != acao["request"]["type"]:
                return self.recusar("Approval response does not match the request.")
            if resposta["type"] == "browser_authentication" and resposta.get("action") != "cancel":
                return self.recusar("Invalid action.")
            if resposta["type"] == "browser_origin_access" and resposta.get("decision") not in ("approve", "deny"):
                return self.recusar("Invalid decision.")
            self.acoes = [a for a in self.acoes if a is not acao]
        else:
            return self.recusar(f"Unknown event type: '{evento['type']}'.")
        for item in self.roteiro.pop(0) if self.roteiro else []:
            if isinstance(item, tuple):
                self.acoes = list(item[1])
                item = {"type": "agent.session.requires_action"}
            self.numero += 1
            item = {**item, "event_id": f"evt_{self.numero}"}
            self.historico.append(item)
            if self.ouvinte is not None:
                self.ouvinte.fila.append(item)
        return httpx2.Response(202, json={})


def molde():
    return moldes.molde_pronto("openai_agents")


def perguntar(provedor, *, template=None, estado=None, pergunta="Compre", **extras):
    return sessao.perguntar(
        template=template or molde(), api_key=CHAVE, model="gpt-6-astra", base_url=BASE,
        instructions="Seja breve.", question=pergunta, tools=[], executar=lambda n, t: None,
        estado=estado, transport=provedor.transporte(), **extras)


def decidir(provedor, rodada, aprovar, *, template=None):
    guardada = json.loads(json.dumps(rodada.aprovacao.para_guardar()))
    return sessao.decidir(
        template=template or molde(), api_key=CHAVE, model="gpt-6-astra", base_url=BASE,
        estado=json.loads(json.dumps(rodada.estado)), aprovacao=guardada, aprovar=aprovar, tools=[],
        executar=lambda n, t: None, transport=provedor.transporte())


class MoldeProntoOficialTests(unittest.TestCase):
    def test_molde_pronto_e_valido(self):
        moldes.validar_molde(molde())

    def test_abre_ouve_antes_de_mandar_e_responde(self):
        provedor = AgentsFalso([[delta("Olá "), delta("mundo"), tela(), fim()]])
        rodada = perguntar(provedor)
        self.assertEqual(rodada.text, "Olá mundo")
        self.assertEqual(rodada.imagens, [JPEG])
        eventos = "/v1/agents/sessions/asess_1/events"
        self.assertEqual(provedor.caminhos(), [
            ("POST", "/v1/agents/sessions"), ("GET", f"{eventos}?stream=true"), ("POST", eventos)])
        criar = provedor.corpos()[0]
        self.assertEqual(criar["agent"]["model"], "gpt-6-astra")
        self.assertEqual(criar["environment"]["type"], "openai_hosted")
        self.assertEqual(criar["expires_after"], {"anchor": "last_active_at", "minutes": 30})
        self.assertEqual(provedor.enviados()[0]["input"][0]["content"][0]["text"], "Compre")

    def test_fim_de_subagente_nao_termina_a_vez(self):
        provedor = AgentsFalso([[fim({"id": "t2", "subagent_id": "sub_1"}), delta("Feito"), fim()]])
        self.assertEqual(perguntar(provedor).text, "Feito")

    def test_textos_concluidos_se_somam(self):
        provedor = AgentsFalso([[delta("Pri"), pronto("Primeiro."), pronto("Segundo."), delta("Ter"), fim()]])
        self.assertEqual(perguntar(provedor).text, "Primeiro.\n\nSegundo.\n\nTer")

    def test_pedido_de_site_vem_da_consulta_e_e_aprovado(self):
        provedor = AgentsFalso([[("acao", [SITE])], [delta("Entrei"), fim()]])
        rodada = perguntar(provedor)
        self.assertEqual(rodada.aprovacao.id, "req_1")
        self.assertIn("https://loja.exemplo", rodada.aprovacao.descricao)
        self.assertIn("Abrir a loja", rodada.aprovacao.descricao)
        self.assertTrue(rodada.aprovacao.pode_aprovar)
        self.assertEqual(decidir(provedor, rodada, True).text, "Entrei")
        self.assertEqual(provedor.enviados()[-1], {
            "type": "agent.session.input.computer_use_approval_request_result", "request_id": "req_1",
            "response": {"type": "browser_origin_access", "decision": "approve"}})

    def test_pedido_de_site_negado(self):
        provedor = AgentsFalso([[("acao", [SITE])], [delta("Parei"), fim()]])
        self.assertEqual(decidir(provedor, perguntar(provedor), False).text, "Parei")
        self.assertEqual(provedor.enviados()[-1]["response"]["decision"], "deny")

    def test_pedido_de_login_so_pode_ser_negado(self):
        provedor = AgentsFalso([[("acao", [LOGIN])], [delta("Sem login"), fim()]])
        rodada = perguntar(provedor)
        self.assertFalse(rodada.aprovacao.pode_aprovar)
        antes = len(provedor.pedidos)
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            decidir(provedor, rodada, True)
        self.assertEqual(contexto.exception.code, "aprovacao_invalida")
        self.assertFalse(any(p.method == "POST" for p in provedor.pedidos[antes:]))
        self.assertEqual(decidir(provedor, rodada, False).text, "Sem login")
        self.assertEqual(provedor.enviados()[-1]["response"], {"type": "browser_authentication", "action": "cancel"})

    def test_varios_pedidos_juntos_esperam_uma_decisao_cada(self):
        provedor = AgentsFalso([[("acao", [SITE, LOGIN])], [], [delta("Pronto"), fim()]])
        primeira = perguntar(provedor)
        self.assertEqual(primeira.aprovacao.id, "req_1")
        segunda = decidir(provedor, primeira, True)
        self.assertEqual((segunda.aprovacao.id, segunda.aprovacao.pode_aprovar), ("req_2", False))
        self.assertEqual(decidir(provedor, segunda, False).text, "Pronto")

    def test_cancelar_nega_todos_os_pedidos(self):
        provedor = AgentsFalso([[("acao", [SITE, LOGIN])]])
        rodada = perguntar(provedor)
        sessao.cancelar(template=molde(), api_key=CHAVE, base_url=BASE, estado=rodada.estado,
                        aprovacao=rodada.aprovacao.para_guardar(), transport=provedor.transporte())
        self.assertEqual([e["response"].get("decision") or e["response"]["action"] for e in provedor.enviados()[1:]],
                         ["deny", "cancel"])

    def test_eventos_sem_fim_dizem_os_tipos_que_vieram(self):
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            perguntar(AgentsFalso([[{"type": "agent.novo_tipo"}]]))
        self.assertEqual(contexto.exception.code, "provedor_indisponivel")
        self.assertIn("agent.novo_tipo", contexto.exception.mensagem)

    def test_acao_que_o_molde_nao_conhece(self):
        provedor = AgentsFalso([[("acao", [{"type": "mcp_approval_request", "request_id": "r"}])]])
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            perguntar(provedor)
        self.assertEqual(contexto.exception.code, "molde_sem_aprovacao")
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/asess_1"))

    def test_provedor_que_repete_os_eventos_antigos(self):
        for repetir in (False, True):
            provedor = AgentsFalso([[delta("Um"), ("acao", [SITE])], [delta("Dois"), fim()], [delta("Três"), fim()]],
                                   repetir=repetir)
            primeira = perguntar(provedor)
            segunda = decidir(provedor, primeira, True)
            self.assertEqual(segunda.text, "Dois", repetir)
            self.assertEqual(perguntar(provedor, estado=segunda.estado).text, "Três", repetir)

    def test_erro_do_provedor_vai_no_erro_sem_segredos(self):
        template = molde()
        template["sessao"]["passos"]["criar"]["corpo"]["model"] = "{{modelo}}"
        with mock.patch.object(sessao, "log_event"):
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                perguntar(AgentsFalso([]), template=template)
        self.assertEqual(contexto.exception.code, "pedido_recusado")
        self.assertIn("criar", contexto.exception.mensagem)
        self.assertIn("Unknown parameter: 'model'.", contexto.exception.mensagem)

    def test_evento_de_falha_leva_a_mensagem_limpa(self):
        falha = {"type": "agent.session.turn.failed",
                 "turn": {**RAIZ, "error": {"message": f"Sem\nsaldo {CHAVE} Compre já " + "x" * 2000}}}
        with mock.patch.object(sessao, "log_event"):
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                perguntar(AgentsFalso([[falha]]), pergunta="Compre já")
        mensagem = contexto.exception.mensagem
        self.assertIn("Sem saldo", mensagem)
        self.assertNotIn(CHAVE, mensagem)
        self.assertNotIn("Compre já", mensagem)
        self.assertLessEqual(len(mensagem), 600)

    def test_testar_conexao_nega_e_fecha(self):
        provedor = AgentsFalso([[("acao", [SITE])], [delta("ok"), fim()]])
        sessao.testar_conexao(molde(), CHAVE, "gpt-6-astra", BASE, transport=provedor.transporte())
        self.assertEqual(provedor.enviados()[-1]["response"]["decision"], "deny")
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/asess_1"))

    def test_cancelar_nega_sem_ouvir_e_fecha(self):
        provedor = AgentsFalso([[("acao", [SITE])]])
        rodada = perguntar(provedor)
        antes = len(provedor.pedidos)
        sessao.cancelar(template=molde(), api_key=CHAVE, base_url=BASE, estado=rodada.estado,
                        aprovacao=rodada.aprovacao.para_guardar(), transport=provedor.transporte())
        self.assertEqual(provedor.caminhos()[antes:], [
            ("POST", "/v1/agents/sessions/asess_1/events"), ("DELETE", "/v1/agents/sessions/asess_1")])
        self.assertEqual(provedor.enviados()[-1]["response"]["decision"], "deny")


class PassosLivresTests(unittest.TestCase):
    """Outro provedor, com nomes e métodos quaisquer."""

    def _molde(self):
        return {"sessao": {
            "passos": {
                "Login-1": {"metodo": "POST", "caminho": "/login", "guardar": {"conta": "conta"}},
                "nova_conversa": {"metodo": "PUT", "caminho": "/c/{{conta}}", "guardar": {"conversa": "id"}},
                "contexto": {"metodo": "PATCH", "caminho": "/c/{{conversa}}/contexto", "corpo": {"s": "{{sistema}}"}},
                "perguntar": {"metodo": "POST", "caminho": "/c/{{conversa}}", "formato": "eventos",
                              "corpo": {"q": "{{texto}}"}},
                "sem_uso": {"metodo": "GET", "caminho": "/status"},
                "fechar": {"metodo": "POST", "caminho": "/c/{{conversa}}/fim"},
                "sair": {"metodo": "DELETE", "caminho": "/login"},
            },
            "momentos": {"abrir": ["Login-1", "nova_conversa"], "pergunta": ["contexto", "perguntar"],
                         "encerrar": ["fechar", "sair"]},
            "eventos": {"tipo": "t", "texto": {"tipos": ["x"], "caminho": "v"}, "fim": ["f"]},
        }}

    def test_momentos_rodam_os_passos_em_ordem(self):
        pedidos = []

        def provedor(pedido):
            pedidos.append((pedido.method, pedido.url.path))
            if pedido.url.path == "/v1/c/k2" and pedido.method == "POST":
                return httpx2.Response(200, content=b'data: {"t":"x","v":"oi"}\n\ndata: {"t":"f"}\n\n')
            return httpx2.Response(200, json={"conta": "k1", "id": "k2"})

        moldes.validar_molde(self._molde())
        transporte = httpx2.MockTransport(provedor)
        rodada = sessao.perguntar(template=self._molde(), api_key=None, model="m", base_url=BASE, instructions="i",
                                  question="q", tools=[], executar=lambda n, t: None, transport=transporte)
        self.assertEqual(rodada.text, "oi")
        sessao.encerrar(template=self._molde(), api_key=None, base_url=BASE, estado=rodada.estado,
                        transport=transporte)
        self.assertEqual(pedidos, [
            ("POST", "/v1/login"), ("PUT", "/v1/c/k1"), ("PATCH", "/v1/c/k2/contexto"), ("POST", "/v1/c/k2"),
            ("POST", "/v1/c/k2/fim"), ("DELETE", "/v1/login")])

    def test_encerrar_segue_mesmo_se_um_passo_falhar(self):
        pedidos = []

        def provedor(pedido):
            pedidos.append(pedido.method)
            return httpx2.Response(500 if pedido.method == "POST" else 200, json={})

        with mock.patch.object(sessao, "log_event"):
            sessao.encerrar(template=self._molde(), api_key=None, base_url=BASE,
                            estado={"guardados": {"conta": "a", "conversa": "b"}},
                            transport=httpx2.MockTransport(provedor))
        self.assertEqual(pedidos, ["POST", "DELETE"])

    def test_sessao_que_some_depois_de_aceitar_a_pergunta_nao_repete(self):
        """Repetir a pergunta poderia repetir uma ação já feita."""

        template = self._molde()
        template["sessao"]["passos"]["perguntar"].pop("formato")
        template["sessao"]["passos"]["ouvir"] = {"metodo": "GET", "caminho": "/c/{{conversa}}", "formato": "eventos"}
        perguntas = []

        def provedor(pedido):
            if pedido.method == "POST" and pedido.url.path == "/v1/c/b":
                perguntas.append(1)
            return httpx2.Response(404 if pedido.method == "GET" else 200, json={"conta": "a", "id": "b"})

        with mock.patch.object(sessao, "log_event"), self.assertRaises(ai_provider.ProviderError):
            sessao.perguntar(template=template, api_key=None, model="m", base_url=BASE, instructions="i",
                             question="q", tools=[], executar=lambda n, t: None,
                             estado={"guardados": {"conta": "a", "conversa": "b"}},
                             transport=httpx2.MockTransport(provedor))
        self.assertEqual(len(perguntas), 1)

    def _recusa(self, base, mudar, trecho):
        mudar(base["sessao"])
        with self.assertRaises(moldes.MoldeInvalido) as contexto:
            moldes.validar_molde(base)
        self.assertIn(trecho, str(contexto.exception))

    def test_recusas(self):
        casos = [
            (lambda s: s["momentos"].update(pergunta=["nao_tem"]), "nao_tem"),
            (lambda s: s["momentos"].update(pergunta=[]), "pergunta"),
            (lambda s: s["momentos"].update(outro=["sair"]), "sessao.momentos.outro"),
            (lambda s: s["momentos"].update(pergunta=["perguntar"] * 11), "10"),
            (lambda s: s["passos"].update({"nome ruim": s["passos"]["sair"]}), "nome"),
            (lambda s: s["passos"].update({f"p{i}": s["passos"]["sair"] for i in range(30)}), "30"),
            (lambda s: s["momentos"].update(abrir=["perguntar"]), "perguntar"),
            (lambda s: s["passos"]["fechar"].update(corpo={"a": "{{texto}}"}), "texto"),
            (lambda s: s["passos"]["sair"].update(caminho="/login?k={chave}"), "chave no endereço"),
            (lambda s: s["passos"]["perguntar"].pop("formato"), "ouvir"),
        ]
        for mudar, trecho in casos:
            with self.subTest(trecho):
                self._recusa(self._molde(), mudar, trecho)

    def test_recusas_no_molde_de_agentes(self):
        casos = [
            (lambda s: s["passos"]["mandar_pergunta"].update(ouvindo="nada"), "nada"),
            (lambda s: s["passos"]["mandar_pergunta"].update(ouvindo="criar"), "ouvindo"),
            (lambda s: s["passos"]["mandar_pergunta"].update(formato="eventos"), "ouvindo"),
            (lambda s: s["eventos"]["aprovacao"].update(buscar="nada"), "nada"),
            (lambda s: s["eventos"]["aprovacao"].update(buscar="ouvir_eventos"), "ouvir_eventos"),
            (lambda s: s["eventos"]["aprovacao"]["guardar"].update(sessao="x"), "sessao"),
            (lambda s: s["eventos"]["aprovacao"].pop("id"), "id"),
            (lambda s: s["momentos"]["negar"].pop("outros"), "outros"),
            (lambda s: s["momentos"]["aprovar"].update(conforme="nada"), "nada"),
            (lambda s: s["momentos"]["aprovar"].update(casos={"x": ["nada"]}), "nada"),
            (lambda s: s["momentos"].pop("aprovar"), "aprovar"),
            (lambda s: s["eventos"]["fim"].update(se={"a..b": None}), "se"),
            (lambda s: s["eventos"]["fim"].update(se={"a": {}}), "se"),
            (lambda s: s["eventos"].update(erro_mensagem=[]), "erro_mensagem"),
        ]
        for mudar, trecho in casos:
            with self.subTest(trecho):
                self._recusa(molde(), mudar, trecho)


class AprovacaoGuardadaTests(unittest.TestCase):
    def test_formato_da_1_0_40_continua_valendo(self):
        lida = sessao.Aprovacao.de_guardada(
            {"tipo": "provedor", "id": "a", "descricao": "d", "nome": None, "argumentos": None})
        self.assertEqual(lida.extras, {})
        self.assertTrue(lida.pode_aprovar)

    def test_extras_estranhos_sao_ignorados(self):
        lida = sessao.Aprovacao.de_guardada({"tipo": "provedor", "id": "a", "extras": {"a": {"x": 1}, "b": "ok"},
                                             "pode_aprovar": False})
        self.assertEqual(lida.extras, {"b": "ok"})
        self.assertFalse(lida.pode_aprovar)


class FonteComOuvindoTests(unittest.TestCase):
    def test_resultado_usa_a_escuta_aberta_e_reabre_depois_de_aprovar(self):
        template = molde()
        s = template["sessao"]
        template["ferramenta"] = {"type": "function", "name": "{{nome}}", "parameters": "{{esquema}}"}
        s["passos"]["criar"]["corpo"]["agent"]["tools"].append("{{ferramentas}}")
        s["passos"]["devolver"] = {"metodo": "POST", "caminho": "/agents/sessions/{{sessao}}/events",
                                   "ouvindo": "ouvir_eventos",
                                   "corpo": {"events": [{"type": "r", "id": "{{id}}", "o": "{{resultado}}"}]}}
        s["momentos"]["resultado_da_fonte"] = ["devolver"]
        s["eventos"]["fonte"] = {"tipos": ["f"], "id": "id", "nome": "n", "argumentos": "a"}
        moldes.validar_molde(template)
        for age in (False, True):
            provedor = AgentsFalso([[{"type": "f", "id": "c1", "n": "busca", "a": "{}"}], [delta("Achei"), fim()]])
            receber = provedor.receber

            def aceitar(evento, receber=receber):
                return receber({"type": "agent.session.input.message",
                                "input": [{"role": "user", "content": [{"type": "input_text"}]}]}
                               if evento["type"] == "r" else evento)

            provedor.receber = aceitar
            comum = dict(template=template, api_key=CHAVE, model="m", base_url=BASE,
                         tools=[ai_provider.ToolSpec("busca", "Busca")],
                         executar=lambda n, t: ai_provider.ToolOutcome(text="achado"),
                         transport=provedor.transporte())
            rodada = sessao.perguntar(instructions="i", question="q", precisa_aprovar=lambda n, a=age: a, **comum)
            if age:
                rodada = sessao.decidir(estado=rodada.estado, aprovacao=rodada.aprovacao.para_guardar(),
                                        aprovar=True, **comum)
            self.assertEqual(rodada.text, "Achei")
            abertas = [c for c in provedor.caminhos() if c[0] == "GET"]
            self.assertEqual(len(abertas), 2 if age else 1)


if __name__ == "__main__":
    unittest.main()
