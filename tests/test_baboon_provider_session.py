"""Motor de sessão por passos (baboon/provider_session.py).

Nada aqui chama um provedor real: httpx2.MockTransport faz o papel de um
provedor de sessão (parecido com a API de Agents), com respostas e
eventos escritos à mão. Nenhum valor vem do ambiente da máquina.
"""

import base64
import copy
import hashlib
import json
import unittest
from unittest import mock
from urllib.parse import urlsplit

import httpx2

from baboon import ai_provider
from baboon import provider_session as sessao
from baboon import provider_template as moldes

BASE = "https://agentes.exemplo/v1"
CHAVE = "sk-teste-falsa-123"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"1" * 32).decode()


# Molde no formato da versão 1.0.40 (passos com os nomes antigos, sem
# "momentos"): quem já salvou um assim continua funcionando.
MOLDE_ANTIGO: dict = {
    "sessao": {
        "cabecalhos": {"Authorization": "Bearer {chave}", "OpenAI-Beta": "agents=v1"},
        "passos": {
            "abrir": {
                "metodo": "POST",
                "caminho": "/agents/sessions",
                "corpo": {
                    "model": "{{modelo}}",
                    "instructions": "{{sistema}}",
                    "tools": [{"type": "computer_use", "include_screenshots": True}],
                    "environment": {"type": "openai_hosted"},
                },
                "guardar": {"sessao": "id"},
            },
            "enviar": {
                "metodo": "POST",
                "caminho": "/agents/sessions/{{sessao}}/events",
                "corpo": {"events": [{"type": "user_message", "content": "{{texto}}"}]},
            },
            "ouvir": {"metodo": "GET", "caminho": "/agents/sessions/{{sessao}}/events", "formato": "eventos"},
            "aprovar": {
                "metodo": "POST",
                "caminho": "/agents/sessions/{{sessao}}/events",
                "corpo": {"events": [{
                    "type": "computer_use_approval_request_result",
                    "request_id": "{{pedido}}",
                    "response": {"decision": "approve"},
                }]},
            },
            "negar": {
                "metodo": "POST",
                "caminho": "/agents/sessions/{{sessao}}/events",
                "corpo": {"events": [{
                    "type": "computer_use_approval_request_result",
                    "request_id": "{{pedido}}",
                    "response": {"decision": "deny"},
                }]},
            },
            "encerrar": {"metodo": "DELETE", "caminho": "/agents/sessions/{{sessao}}"},
        },
        "eventos": {
            "tipo": "type",
            "texto": {"tipos": ["turn.output_text.delta"], "caminho": "delta"},
            "texto_completo": {"tipos": ["turn.output_text.done"], "caminho": "text"},
            "imagem": {"tipos": ["computer_use.screenshot"], "caminho": "image_url"},
            "aprovacao": {
                "tipos": ["requires_action"],
                "id": "action.id",
                "descricao": "action.description",
                "imagem": "action.screenshot",
            },
            "fim": ["turn.completed", "idle"],
            "erro": ["turn.failed", "turn.cancelled", "error"],
            "erro_mensagem": "error.message",
        },
        "aprovacao_expira_minutos": 10,
    },
}


def _molde_antigo() -> dict:
    return copy.deepcopy(MOLDE_ANTIGO)


def _sse(*eventos) -> bytes:
    partes = []
    for evento in eventos:
        if isinstance(evento, bytes):
            partes.append(evento)
        else:
            partes.append(b"data: " + json.dumps(evento).encode() + b"\n\n")
    return b"".join(partes)


class Provedor:
    """Provedor falso. `roteiro` é uma lista de listas de eventos: cada
    vez que alguém ouve, recebe a próxima lista."""

    def __init__(self, sessao_id="sess_1", roteiro=None, status=None):
        self.sessao_id = sessao_id
        self.roteiro = list(roteiro or [])
        self.status = status or {}
        self.pedidos: list[httpx2.Request] = []

    def corpo(self, indice):
        conteudo = self.pedidos[indice].content
        return json.loads(conteudo) if conteudo else None

    def caminhos(self):
        return [(p.method, p.url.raw_path.decode()) for p in self.pedidos]

    def __call__(self, pedido: httpx2.Request) -> httpx2.Response:
        self.pedidos.append(pedido)
        caminho = pedido.url.raw_path.decode()
        for (metodo, prefixo), status in self.status.items():
            if pedido.method == metodo and caminho.startswith(prefixo):
                return httpx2.Response(status, json={"error": {"message": f"falhou {CHAVE}"}})
        if pedido.method == "POST" and caminho == "/v1/agents/sessions":
            return httpx2.Response(200, json={"id": self.sessao_id})
        if pedido.method == "GET" and caminho.endswith("/events"):
            eventos = self.roteiro.pop(0) if self.roteiro else []
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=_sse(*eventos))
        if pedido.method in ("POST", "DELETE"):
            return httpx2.Response(202, json={})
        return httpx2.Response(404, json={})

    def transporte(self):
        return httpx2.MockTransport(self)


def _texto(*partes, fim="turn.completed"):
    eventos = [{"type": "turn.output_text.delta", "delta": p} for p in partes]
    return eventos + [{"type": fim}]


def _pedido_de_aprovacao(ident="acao_1", imagem=PNG):
    acao = {"id": ident, "description": "Clicar em Enviar"}
    if imagem is not None:
        acao["screenshot"] = imagem
    return {"type": "requires_action", "action": acao}


def _perguntar(provedor, *, molde=None, estado=None, tools=(), executar=None, precisa_aprovar=None, limites=None,
               pergunta="Oi"):
    return sessao.perguntar(
        template=molde or _molde_antigo(),
        api_key=CHAVE,
        model="computer-use-1",
        base_url=BASE,
        instructions="Seja breve.",
        question=pergunta,
        tools=list(tools),
        executar=executar or (lambda nome, texto: ai_provider.ToolOutcome(text="nada")),
        precisa_aprovar=precisa_aprovar,
        estado=estado,
        transport=provedor.transporte(),
        limites=limites,
    )


def _decidir(provedor, rodada, aprovar, *, molde=None, tools=(), executar=None):
    return sessao.decidir(
        template=molde or _molde_antigo(),
        api_key=CHAVE,
        model="computer-use-1",
        base_url=BASE,
        estado=rodada.estado,
        aprovacao=rodada.aprovacao.para_guardar(),
        aprovar=aprovar,
        tools=list(tools),
        executar=executar or (lambda nome, texto: ai_provider.ToolOutcome(text="nada")),
        transport=provedor.transporte(),
    )


def _molde_com_fontes():
    molde = _molde_antigo()
    molde["ferramenta"] = {"type": "function", "name": "{{nome}}", "description": "{{descricao}}",
                           "parameters": "{{esquema}}"}
    molde["sessao"]["passos"]["abrir"]["corpo"]["tools"] = [
        {"type": "computer_use", "include_screenshots": True}, "{{ferramentas}}"
    ]
    molde["sessao"]["passos"]["resultado_da_fonte"] = {
        "metodo": "POST",
        "caminho": "/agents/sessions/{{sessao}}/events",
        "corpo": {"events": [{"type": "function_call_output", "call_id": "{{id}}", "output": "{{resultado}}"}]},
    }
    molde["sessao"]["eventos"]["fonte"] = {
        "tipos": ["function_call"], "id": "call_id", "nome": "name", "argumentos": "arguments",
    }
    return molde


class MoldesExistentesTests(unittest.TestCase):
    def test_moldes_claude_e_openai_continuam_byte_identicos(self):
        # O molde Claude ganhou as seções opcionais "modelos" e
        # pedido.saida_json; tirando as duas, o resto é o de antes.
        esperado = {
            "claude": "d5a0d7c7a206360bdb24b9223c0ae0c29b53ab3d77adec24f17b3cf6619272f6",
            "openai": "c45c62177ddea08380c39275b76b96ad567039832bac97fb62a0dca7a9103668",
        }
        for nome, hash_esperado in esperado.items():
            molde = moldes.molde_pronto(nome)
            # resposta.uso (tokens) é opcional e nova nos dois moldes.
            self.assertIn("uso", molde["resposta"])
            molde["resposta"].pop("uso")
            if nome == "claude":
                self.assertIn("modelos", molde)
                self.assertIn("saida_json", molde["pedido"])
                molde.pop("modelos")
                molde["pedido"].pop("saida_json")
                # pedido.no_modo_estrito (modo fixo estrito) é opcional e nova.
                molde["pedido"].pop("no_modo_estrito")
                # Pedido de cache da Anthropic: novo e apagável no molde.
                self.assertEqual(molde["pedido"]["corpo"].pop("cache_control"), {"type": "ephemeral"})
            texto = json.dumps(molde, sort_keys=True, ensure_ascii=False)
            self.assertEqual(hashlib.sha256(texto.encode()).hexdigest(), hash_esperado, nome)
        completo = json.dumps(moldes.molde_pronto("claude"), sort_keys=True, ensure_ascii=False)
        self.assertEqual(
            hashlib.sha256(completo.encode()).hexdigest(),
            "4310f9df11e4bacde1be054a285e93107ca5d3c4b05f3edc3f918d042cc146a7",  # com resposta.uso, pedido.no_modo_estrito e cache_control
        )

    def test_preencher_antigo_nao_espalha_listas(self):
        self.assertEqual(moldes.preencher(["a", "{{x}}"], {"x": [1, 2]}), ["a", [1, 2]])


class ValidacaoDoMoldeDeSessaoTests(unittest.TestCase):
    def _recusa(self, mudar, trecho=None):
        molde = _molde_antigo()
        mudar(molde)
        with self.assertRaises(moldes.MoldeInvalido) as contexto:
            moldes.validar_molde(molde)
        if trecho:
            self.assertIn(trecho, str(contexto.exception))

    def test_molde_pronto_de_agentes_valido(self):
        molde = _molde_antigo()
        self.assertIs(moldes.validar_molde(molde), molde)
        self.assertTrue(moldes.e_sessao(molde))
        self.assertFalse(moldes.e_sessao(moldes.molde_pronto("openai")))
        self.assertFalse(moldes.tem_ferramentas(molde))

    def test_molde_com_fontes_valido(self):
        molde = _molde_com_fontes()
        moldes.validar_molde(molde)
        self.assertTrue(moldes.tem_ferramentas(molde))

    def test_fontes_pela_metade_recusadas(self):
        def mudar(molde):
            molde.update(_molde_com_fontes())
            del molde["sessao"]["passos"]["resultado_da_fonte"]

        self._recusa(mudar, "resultado_da_fonte")

    def test_campo_desconhecido(self):
        self._recusa(lambda m: m["sessao"].update({"extra": 1}), "sessao.extra")
        self._recusa(lambda m: m["sessao"]["passos"]["enviar"].update({"x": 1}))
        self._recusa(lambda m: m.update({"pedido": {}}))

    def test_metodo_fora_da_lista(self):
        self._recusa(lambda m: m["sessao"]["passos"]["enviar"].update({"metodo": "TRACE"}), "metodo")

    def test_variavel_no_caminho_precisa_ser_guardada(self):
        self._recusa(
            lambda m: m["sessao"]["passos"]["enviar"].update({"caminho": "/agents/sessions/{{outra}}/events"}),
            "outra",
        )

    def test_variavel_no_caminho_ocupa_o_trecho_inteiro(self):
        self._recusa(
            lambda m: m["sessao"]["passos"]["enviar"].update({"caminho": "/agents/sessions/x{{sessao}}/events"})
        )

    def test_caminho_com_pontos_ou_absoluto(self):
        self._recusa(lambda m: m["sessao"]["passos"]["enviar"].update({"caminho": "/a/../b"}))
        self._recusa(lambda m: m["sessao"]["passos"]["enviar"].update({"caminho": "//outro.exemplo/a"}))
        self._recusa(lambda m: m["sessao"]["passos"]["enviar"].update({"caminho": "https://outro.exemplo/a"}))

    def test_chave_so_nos_cabecalhos(self):
        self._recusa(
            lambda m: m["sessao"]["passos"]["enviar"]["corpo"].update({"k": "{chave}"}), "{chave}"
        )

    def test_chave_no_endereco_precisa_estar_liberada(self):
        def mudar(molde):
            molde["sessao"]["passos"]["abrir"]["caminho"] = "/agents/sessions?key={chave}"

        self._recusa(mudar, "chave no endereço")
        molde = _molde_antigo()
        mudar(molde)
        moldes.validar_molde(molde, chave_no_endereco=True)
        self.assertTrue(moldes.chave_no_endereco(molde))
        self.assertFalse(moldes.chave_no_endereco(_molde_antigo()))

    def test_passos_obrigatorios(self):
        self._recusa(lambda m: m["sessao"]["passos"].pop("enviar"), "enviar")
        self._recusa(lambda m: m["sessao"]["eventos"].pop("fim"), "fim")

    def test_aprovacao_precisa_de_aprovar_e_negar(self):
        self._recusa(lambda m: m["sessao"]["passos"].pop("negar"), "negar")

    def test_variavel_desconhecida_no_corpo(self):
        self._recusa(
            lambda m: m["sessao"]["passos"]["enviar"]["corpo"].update({"x": "{{resultado}}"}), "resultado"
        )

    def test_prazo_da_aprovacao(self):
        self._recusa(lambda m: m["sessao"].update({"aprovacao_expira_minutos": 0}))
        self._recusa(lambda m: m["sessao"].update({"aprovacao_expira_minutos": 1441}))
        self.assertEqual(moldes.prazo_da_aprovacao_minutos(_molde_antigo()), 10)


class ConversaTests(unittest.TestCase):
    def test_abre_envia_e_ouve(self):
        provedor = Provedor(roteiro=[_texto("Olá, ", "mundo.")])
        rodada = _perguntar(provedor)
        self.assertEqual(rodada.text, "Olá, mundo.")
        self.assertIsNone(rodada.aprovacao)
        self.assertEqual(
            provedor.caminhos(),
            [("POST", "/v1/agents/sessions"), ("POST", "/v1/agents/sessions/sess_1/events"),
             ("GET", "/v1/agents/sessions/sess_1/events")],
        )
        primeiro = provedor.pedidos[0]
        self.assertEqual(primeiro.headers["authorization"], f"Bearer {CHAVE}")
        self.assertEqual(primeiro.headers["openai-beta"], "agents=v1")
        self.assertEqual(provedor.corpo(0)["model"], "computer-use-1")
        self.assertIn("Seja breve.", provedor.corpo(0)["instructions"])
        self.assertEqual(provedor.corpo(1)["events"][0]["content"], "Oi")
        self.assertEqual(rodada.estado, {"guardados": {"sessao": "sess_1"}})
        self.assertNotIn(CHAVE, json.dumps(rodada.estado))

    def test_segunda_pergunta_usa_a_mesma_sessao(self):
        provedor = Provedor(roteiro=[_texto("Um."), _texto("Dois.")])
        primeira = _perguntar(provedor)
        segunda = _perguntar(provedor, estado=primeira.estado)
        self.assertEqual(segunda.text, "Dois.")
        self.assertEqual([c for c in provedor.caminhos() if c[1] == "/v1/agents/sessions"], [("POST", "/v1/agents/sessions")])

    def test_texto_completo_substitui_os_pedacos(self):
        eventos = [{"type": "turn.output_text.delta", "delta": "Ol"},
                   {"type": "turn.output_text.done", "text": "Olá inteiro."}, {"type": "turn.completed"}]
        self.assertEqual(_perguntar(Provedor(roteiro=[eventos])).text, "Olá inteiro.")

    def test_sse_com_varias_linhas_comentarios_e_done(self):
        bruto = (
            b": comentario\n\n"
            b'data: {"type": "turn.output_text.delta",\n'
            b'data:  "delta": "A"}\n\n'
            b"event: x\ndata: nao e json\n\n"
            b'data: {"type": "turn.output_text.delta", "delta": "B"}\r\n\r\n'
            b"data: [DONE]\n\n"
        )
        provedor = Provedor(roteiro=[[bruto]])
        rodada = _perguntar(provedor)
        self.assertEqual(rodada.text, "AB")

    def test_resposta_vazia(self):
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            _perguntar(Provedor(roteiro=[[{"type": "turn.completed"}]]))
        self.assertEqual(contexto.exception.code, "resposta_vazia")

    def test_evento_de_erro_encerra_a_sessao(self):
        provedor = Provedor(roteiro=[[{"type": "turn.failed", "error": {"message": f"quebrou {CHAVE}"}}]])
        with mock.patch.object(sessao, "log_event") as log:
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _perguntar(provedor)
        self.assertEqual(contexto.exception.code, "provedor_indisponivel")
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/sess_1"))
        registrado = " ".join(str(c) for c in log.call_args_list)
        self.assertIn("quebrou", registrado)
        self.assertNotIn(CHAVE, registrado)

    def test_http_401_vira_chave_invalida_sem_vazar(self):
        provedor = Provedor(status={("POST", "/v1/agents/sessions"): 401})
        with mock.patch.object(sessao, "log_event") as log:
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _perguntar(provedor)
        self.assertEqual(contexto.exception.code, "chave_invalida")
        self.assertNotIn(CHAVE, " ".join(str(c) for c in log.call_args_list))

    def test_redirecionamento_nao_e_seguido(self):
        def provedor(pedido):
            return httpx2.Response(302, headers={"location": "https://outro.exemplo/x"})

        with self.assertRaises(ai_provider.ProviderError):
            sessao.perguntar(
                template=_molde_antigo(), api_key=CHAVE, model="m", base_url=BASE,
                instructions="", question="Oi", tools=[], executar=lambda n, t: None,
                transport=httpx2.MockTransport(provedor),
            )

    def test_sessao_expirada_no_provedor_abre_outra(self):
        provedor = Provedor(sessao_id="sess_2", roteiro=[_texto("Nova.")],
                            status={("POST", "/v1/agents/sessions/sess_velha/events"): 404})
        rodada = _perguntar(provedor, estado={"guardados": {"sessao": "sess_velha"}})
        self.assertEqual(rodada.text, "Nova.")
        self.assertEqual(rodada.estado, {"guardados": {"sessao": "sess_2"}})

    def test_valor_guardado_igual_a_chave_e_recusado(self):
        provedor = Provedor(sessao_id=CHAVE)
        with self.assertRaises(ai_provider.ProviderError):
            _perguntar(provedor)
        self.assertEqual(len(provedor.pedidos), 1)


class EnderecoSeguroTests(unittest.TestCase):
    def _hosts(self, provedor):
        return {urlsplit(str(p.url)).netloc for p in provedor.pedidos}

    def test_ponto_ponto_capturado_e_recusado(self):
        for valor in ("..", "."):
            provedor = Provedor(sessao_id=valor)
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _perguntar(provedor)
            self.assertEqual(contexto.exception.code, "molde_campo")
            self.assertEqual(len(provedor.pedidos), 1, valor)

    def test_valores_perigosos_ficam_codificados_no_mesmo_lugar(self):
        casos = {
            "%2e%2e": "/v1/agents/sessions/%252e%252e/events",
            "//evil.com": "/v1/agents/sessions/%2F%2Fevil.com/events",
            "https://evil.com/x": "/v1/agents/sessions/https%3A%2F%2Fevil.com%2Fx/events",
            "a/../../b": "/v1/agents/sessions/a%2F..%2F..%2Fb/events",
            "a?b=c#d": "/v1/agents/sessions/a%3Fb%3Dc%23d/events",
        }
        for valor, caminho in casos.items():
            provedor = Provedor(sessao_id=valor, roteiro=[_texto("ok")])
            _perguntar(provedor)
            self.assertEqual(provedor.caminhos()[1], ("POST", caminho), valor)
            self.assertEqual(self._hosts(provedor), {"agentes.exemplo"}, valor)

    def test_valor_que_nao_e_texto_recusado(self):
        provedor = Provedor(sessao_id={"a": 1})
        with self.assertRaises(ai_provider.ProviderError):
            _perguntar(provedor)
        self.assertEqual(len(provedor.pedidos), 1)

    def test_url_final_fica_dentro_do_endereco_base(self):
        with self.assertRaises(ai_provider.ProviderError):
            sessao.montar_url(BASE, "/x/{{a}}", {"a": ".."}, None)
        self.assertEqual(sessao.montar_url(BASE, "/x/{{a}}", {"a": "b c"}, None), BASE + "/x/b%20c")
        self.assertEqual(
            sessao.montar_url(BASE, "/x?k={chave}&c={{a}}", {"a": "1&2"}, "k/1"), BASE + "/x?k=k%2F1&c=1%262"
        )
        self.assertEqual(sessao.montar_url(BASE, "/x?k={chave}", {}, None), BASE + "/x")


class AprovacaoTests(unittest.TestCase):
    def test_pedido_de_aprovacao_para_e_devolve_a_tela(self):
        provedor = Provedor(roteiro=[[{"type": "turn.output_text.delta", "delta": "Vou clicar."},
                                      _pedido_de_aprovacao()]])
        rodada = _perguntar(provedor)
        self.assertEqual(rodada.text, "Vou clicar.")
        self.assertEqual(rodada.aprovacao.tipo, "provedor")
        self.assertEqual(rodada.aprovacao.id, "acao_1")
        self.assertEqual(rodada.aprovacao.descricao, "Clicar em Enviar")
        self.assertEqual(rodada.aprovacao.imagem, PNG)
        guardada = rodada.aprovacao.para_guardar()
        self.assertNotIn("imagem", guardada)
        json.dumps(guardada)

    def test_aprovar_envia_approve_e_continua(self):
        provedor = Provedor(roteiro=[[_pedido_de_aprovacao()], _texto("Enviado.")])
        rodada = _perguntar(provedor)
        depois = _decidir(provedor, rodada, True)
        self.assertEqual(depois.text, "Enviado.")
        corpo = provedor.corpo(-2)
        self.assertEqual(corpo["events"][0]["type"], "computer_use_approval_request_result")
        self.assertEqual(corpo["events"][0]["request_id"], "acao_1")
        self.assertEqual(corpo["events"][0]["response"]["decision"], "approve")

    def test_negar_envia_deny(self):
        provedor = Provedor(roteiro=[[_pedido_de_aprovacao()], _texto("Não enviei.")])
        rodada = _perguntar(provedor)
        depois = _decidir(provedor, rodada, False)
        self.assertEqual(depois.text, "Não enviei.")
        self.assertEqual(provedor.corpo(-2)["events"][0]["response"]["decision"], "deny")

    def test_negar_sem_mais_texto_nao_e_erro(self):
        provedor = Provedor(roteiro=[[_pedido_de_aprovacao()], [{"type": "turn.completed"}]])
        rodada = _perguntar(provedor)
        depois = _decidir(provedor, rodada, False)
        self.assertEqual(depois.text, "")

    def test_imagens_aceitas_e_recusadas(self):
        grande = "data:image/png;base64," + base64.b64encode(b"\x89PNG" + b"0" * (sessao.MAX_IMAGEM_BYTES + 1)).decode()
        casos = {
            PNG: PNG,
            JPEG: JPEG,
            "https://evil.com/a.png": None,
            "data:image/svg+xml;base64,PHN2Zz4=": None,
            "data:image/png;base64,@@@": None,
            grande: None,
            "data:image/png;base64," + base64.b64encode(b"<html>").decode(): None,
        }
        for entrada, esperado in casos.items():
            self.assertEqual(sessao.imagem_segura(entrada), esperado, entrada[:40])

    def test_imagens_avulsas_entram_na_rodada_com_teto(self):
        eventos = [{"type": "computer_use.screenshot", "image_url": PNG} for _ in range(sessao.MAX_IMAGENS + 2)]
        eventos.append({"type": "computer_use.screenshot", "image_url": "https://evil.com/x.png"})
        provedor = Provedor(roteiro=[eventos + _texto("Pronto.")])
        rodada = _perguntar(provedor)
        self.assertEqual(len(rodada.imagens), sessao.MAX_IMAGENS)
        self.assertTrue(all(i == PNG for i in rodada.imagens))

    def test_evento_grande_demais(self):
        enorme = {"type": "turn.output_text.delta", "delta": "x" * (sessao.MAX_EVENTO_BYTES + 10)}
        with self.assertRaises(ai_provider.ProviderError):
            _perguntar(Provedor(roteiro=[[enorme, {"type": "turn.completed"}]]))


class FontesNaSessaoTests(unittest.TestCase):
    TOOLS = [ai_provider.ToolSpec("s1_buscar", "Busca"), ai_provider.ToolSpec("s1_enviar", "Envia")]

    def test_funcao_que_le_roda_e_devolve_o_resultado(self):
        chamadas = []

        def executar(nome, texto):
            chamadas.append((nome, texto))
            return ai_provider.ToolOutcome(excerpts=[ai_provider.Excerpt("Férias: 30 dias", "rh.pdf")])

        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "s1_buscar",
                                       "arguments": "{\"texto\": \"férias\"}"}] + _texto("São 30 dias [1].")])
        rodada = _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar)
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(rodada.text, "São 30 dias [1].")
        self.assertEqual(rodada.cited_indexes, {0})
        self.assertEqual(rodada.tool_calls, 1)
        ferramentas = provedor.corpo(0)["tools"]
        self.assertEqual(ferramentas[0]["type"], "computer_use")
        self.assertEqual([f["name"] for f in ferramentas[1:]], ["s1_buscar", "s1_enviar"])
        resultado = [provedor.corpo(i) for i, p in enumerate(provedor.pedidos)
                     if p.method == "POST" and "events" in provedor.corpo(i)
                     and provedor.corpo(i)["events"][0]["type"] == "function_call_output"]
        self.assertEqual(resultado[0]["events"][0]["call_id"], "c1")
        self.assertIn("Férias: 30 dias", resultado[0]["events"][0]["output"])

    def test_funcao_que_age_pede_aprovacao_antes(self):
        chamadas = []

        def executar(nome, texto):
            chamadas.append(nome)
            return ai_provider.ToolOutcome(text="enviado")

        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c9", "name": "s1_enviar",
                                       "arguments": "{\"texto\": \"oi\"}"}], _texto("Feito.")])
        rodada = _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar,
                            precisa_aprovar=lambda nome: nome == "s1_enviar")
        self.assertEqual(chamadas, [])
        self.assertEqual(rodada.aprovacao.tipo, "fonte")
        self.assertEqual(rodada.aprovacao.nome, "s1_enviar")
        self.assertEqual(rodada.aprovacao.id, "c9")
        depois = _decidir(provedor, rodada, True, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar)
        self.assertEqual(chamadas, ["s1_enviar"])
        self.assertEqual(depois.text, "Feito.")

    def test_funcao_que_age_negada_nao_roda(self):
        chamadas = []
        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c9", "name": "s1_enviar",
                                       "arguments": "{}"}], _texto("Ok, não enviei.")])
        rodada = _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS,
                            executar=lambda n, t: chamadas.append(n), precisa_aprovar=lambda nome: True)
        _decidir(provedor, rodada, False, molde=_molde_com_fontes(), tools=self.TOOLS,
                 executar=lambda n, t: chamadas.append(n))
        self.assertEqual(chamadas, [])
        saida = provedor.corpo(-2)["events"][0]
        self.assertEqual(saida["call_id"], "c9")
        self.assertIn("negou", saida["output"])

    def test_funcao_inexistente(self):
        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "rm_rf",
                                       "arguments": "{}"}] + _texto("Não consegui.")])
        _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS)
        saida = [provedor.corpo(i) for i, p in enumerate(provedor.pedidos) if p.method == "POST"][-1]
        self.assertIn("inexistente", saida["events"][0]["output"])

    def test_resultado_grande_vai_cortado_com_aviso(self):
        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "s1_buscar",
                                       "arguments": "{\"texto\": \"x\"}"}] + _texto("Pronto.")])
        _perguntar(
            provedor, molde=_molde_com_fontes(), tools=self.TOOLS,
            executar=lambda nome, texto: ai_provider.ToolOutcome(text="z" * 5000),
            limites=ai_provider.Limites(max_tool_result_chars=1000),
        )
        enviados = "".join(json.dumps(provedor.corpo(i)) for i, p in enumerate(provedor.pedidos) if p.method == "POST")
        self.assertEqual(enviados.count("z" * 1000), 1)
        self.assertNotIn("z" * 1001, enviados)
        self.assertIn("Resultado cortado", enviados)

    def test_fontes_sem_molde_de_fontes(self):
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            _perguntar(Provedor(), tools=self.TOOLS)
        self.assertEqual(contexto.exception.code, "molde_incompleto")


class FerramentaComEsquemaNaSessaoTests(unittest.TestCase):
    ESQUEMA = {"type": "object", "properties": {"relatorio": {"type": "string"}}}
    TOOLS = [ai_provider.ToolSpec("s1_buscar", "Busca"),
             ai_provider.ToolSpec("mcp_1_apagar", "Apaga", input_schema=ESQUEMA)]

    def test_esquema_vai_para_a_ia_e_argumentos_viram_dicionario(self):
        chamadas = []

        def executar(nome, argumento):
            chamadas.append((nome, argumento))
            return ai_provider.ToolOutcome(text="ok")

        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "mcp_1_apagar",
                                       "arguments": "{\"relatorio\": \"Vendas\"}"}] + _texto("Pronto.")])
        _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar)
        self.assertEqual(chamadas, [("mcp_1_apagar", {"relatorio": "Vendas"})])
        ferramentas = {f.get("name"): f for f in provedor.corpo(0)["tools"]}
        self.assertEqual(ferramentas["mcp_1_apagar"]["parameters"], self.ESQUEMA)
        self.assertEqual(ferramentas["s1_buscar"]["parameters"], ai_provider.TOOL_INPUT_SCHEMA)

    def test_aprovacao_executa_exatamente_os_argumentos_aprovados(self):
        chamadas = []

        def executar(nome, argumento):
            chamadas.append((nome, argumento))
            return ai_provider.ToolOutcome(text="apagado")

        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c7", "name": "mcp_1_apagar",
                                       "arguments": "{\"relatorio\": \"Vendas\"}"}], _texto("Feito.")])
        rodada = _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar,
                            precisa_aprovar=lambda nome: True)
        self.assertEqual(chamadas, [])
        guardada = sessao.Aprovacao.de_guardada(rodada.aprovacao.para_guardar())
        self.assertEqual(json.loads(guardada.argumentos), {"relatorio": "Vendas"})
        rodada.aprovacao = guardada
        _decidir(provedor, rodada, True, molde=_molde_com_fontes(), tools=self.TOOLS, executar=executar)
        self.assertEqual(chamadas, [("mcp_1_apagar", {"relatorio": "Vendas"})])

    def test_argumentos_invalidos_nao_pedem_aprovacao_nem_executam(self):
        chamadas = []
        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "mcp_1_apagar",
                                       "arguments": "[1, 2]"}] + _texto("Não deu.")])
        rodada = _perguntar(provedor, molde=_molde_com_fontes(), tools=self.TOOLS,
                            executar=lambda n, a: chamadas.append(n), precisa_aprovar=lambda nome: True)
        self.assertEqual(chamadas, [])
        self.assertIsNone(rodada.aprovacao)
        saida = [provedor.corpo(i) for i, p in enumerate(provedor.pedidos) if p.method == "POST"][-1]
        self.assertIn("argumentos inválidos", saida["events"][0]["output"])


class EncerrarETestarTests(unittest.TestCase):
    def test_encerrar_nunca_lanca(self):
        provedor = Provedor(status={("DELETE", "/v1/agents/sessions/"): 500})
        sessao.encerrar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado={"guardados": {"sessao": "s"}}, transport=provedor.transporte())
        sessao.encerrar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado={"guardados": {"sessao": ".."}}, transport=provedor.transporte())
        sessao.encerrar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado=None, transport=provedor.transporte())
        self.assertEqual(provedor.caminhos(), [("DELETE", "/v1/agents/sessions/s")])

    def test_cancelar_nega_o_pedido_do_provedor_e_encerra(self):
        provedor = Provedor(roteiro=[_texto("parei")])
        sessao.cancelar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado={"guardados": {"sessao": "s"}},
                        aprovacao={"tipo": "provedor", "id": "a1", "descricao": "Clicar"},
                        transport=provedor.transporte())
        self.assertEqual(provedor.caminhos()[0], ("POST", "/v1/agents/sessions/s/events"))
        self.assertEqual(provedor.corpo(0)["events"][0]["response"]["decision"], "deny")
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/s"))

    def test_cancelar_funcao_da_fonte_so_encerra_e_nunca_lanca(self):
        provedor = Provedor(status={("DELETE", "/v1/agents/sessions/"): 500})
        sessao.cancelar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado={"guardados": {"sessao": "s"}},
                        aprovacao={"tipo": "fonte", "id": "c1", "nome": "s1_apagar"},
                        transport=provedor.transporte())
        self.assertEqual(provedor.caminhos(), [("DELETE", "/v1/agents/sessions/s")])
        sessao.cancelar(template=_molde_antigo(), api_key=CHAVE, base_url=BASE,
                        estado=None, aprovacao="lixo", transport=provedor.transporte())

    def test_erro_inesperado_na_funcao_tambem_encerra(self):
        def executar(nome, texto):
            raise RuntimeError("quebrou")

        provedor = Provedor(roteiro=[[{"type": "function_call", "call_id": "c1", "name": "s1_buscar",
                                       "arguments": "{}"}] + _texto("x")])
        tools = [ai_provider.ToolSpec("s1_buscar", "Busca")]
        with self.assertRaises(RuntimeError):
            _perguntar(provedor, molde=_molde_com_fontes(), tools=tools, executar=executar)
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/sess_1"))

    def test_id_que_contem_a_pergunta_nao_e_recusado(self):
        provedor = Provedor(sessao_id="sess_Oi_tudo_bem", roteiro=[_texto("ok")])
        rodada = _perguntar(provedor, pergunta="Oi_tudo_bem")
        self.assertEqual(rodada.estado, {"guardados": {"sessao": "sess_Oi_tudo_bem"}})

    def test_testar_conexao_nega_toda_aprovacao_e_encerra(self):
        provedor = Provedor(roteiro=[[_pedido_de_aprovacao("a1")], [_pedido_de_aprovacao("a2")], _texto("ok")])
        sessao.testar_conexao(_molde_antigo(), CHAVE, "m", BASE,
                              transport=provedor.transporte())
        decisoes = [provedor.corpo(i)["events"][0]["response"]["decision"]
                    for i, p in enumerate(provedor.pedidos)
                    if p.method == "POST" and "events" in (provedor.corpo(i) or {})
                    and "response" in provedor.corpo(i)["events"][0]]
        self.assertEqual(decisoes, ["deny", "deny"])
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/sess_1"))

    def test_testar_conexao_sem_texto_falha_e_encerra(self):
        provedor = Provedor(roteiro=[[{"type": "turn.completed"}]])
        with self.assertRaises(ai_provider.ProviderError):
            sessao.testar_conexao(_molde_antigo(), CHAVE, "m", BASE,
                                  transport=provedor.transporte())
        self.assertEqual(provedor.caminhos()[-1], ("DELETE", "/v1/agents/sessions/sess_1"))

    def test_molde_pronto_e_uma_copia(self):
        molde = _molde_antigo()
        molde["sessao"]["passos"].clear()
        self.assertTrue(_molde_antigo()["sessao"]["passos"])
        self.assertIsNot(copy.deepcopy(molde), molde)


if __name__ == "__main__":
    unittest.main()
