"""Motor dos Assistentes guiado pelo molde do provedor.

Nada aqui chama um provedor real: httpx2.MockTransport responde no
lugar do provedor, e as chaves são valores falsos escritos à mão.

Cobre os dois moldes prontos (Claude e OpenAI) e um molde inventado,
para provar que nenhum provedor está fixo no código: limite de 5
chamadas, resposta final forçada sem ferramentas, ferramenta
inexistente, citação [n], recusa, corte, troca de modelo (fallback),
erro HTTP sem corpo bruto e o teste de conexão.
"""

import copy
import json
import unittest
from unittest import mock

import httpx2

from baboon import ai_provider
from baboon import provider_template as moldes


TOOLS = [ai_provider.ToolSpec("s1_buscar", "Fonte RH, função buscar."), ai_provider.ToolSpec("s1_listar", "Lista.")]
CLAUDE = moldes.MOLDE_CLAUDE
OPENAI = moldes.MOLDE_OPENAI


def _executar_registrando(chamadas):
    def executar(nome, texto):
        chamadas.append((nome, texto))
        return ai_provider.ToolOutcome(
            excerpts=[ai_provider.Excerpt(texto=f"trecho {len(chamadas)}", arquivo=f"arq{len(chamadas)}.pdf")]
        )

    return executar


def _transporte(respostas, pedidos):
    fila = list(respostas)

    def handler(request):
        pedidos.append((str(request.url), dict(request.headers), json.loads(request.content)))
        status, corpo = fila.pop(0)
        return httpx2.Response(status, json=corpo)

    return httpx2.MockTransport(handler)


def _responder(molde, respostas, chamadas, *, api_key="chave-falsa", tools=TOOLS, base_url="https://ia.exemplo/v1", history=()):
    pedidos = []
    resposta = ai_provider.responder(
        template=molde, api_key=api_key, model="modelo-x", base_url=base_url,
        instructions="Seja breve.", history=list(history), question="Quantos dias?",
        tools=tools, executar=_executar_registrando(chamadas), transport=_transporte(respostas, pedidos),
    )
    return resposta, pedidos


# ------------------------------------------------------------ Claude

def _claude(content, stop="end_turn", model="modelo-x"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": model,
            "content": content, "stop_reason": stop}


def _tool_use(indice, nome="s1_buscar", texto="férias"):
    return {"type": "tool_use", "id": f"tu_{indice}", "name": nome, "input": {"texto": texto}}


class ClaudeTemplateTests(unittest.TestCase):
    def test_volta_com_fonte_e_citacao_numerada(self):
        chamadas = []
        resposta, pedidos = _responder(
            CLAUDE,
            [(200, _claude([_tool_use(1)], "tool_use")), (200, _claude([{"type": "text", "text": "São 30 dias [1]."}]))],
            chamadas,
        )
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(resposta.text, "São 30 dias [1].")
        self.assertEqual(resposta.cited_indexes, {0})
        self.assertEqual(resposta.tool_calls, 1)

        url, cabecalhos, corpo = pedidos[0]
        self.assertEqual(url, "https://ia.exemplo/v1/messages")
        self.assertEqual(cabecalhos["x-api-key"], "chave-falsa")
        self.assertEqual(cabecalhos["anthropic-version"], "2023-06-01")
        self.assertEqual(corpo["model"], "modelo-x")
        self.assertIn("Seja breve.", corpo["system"])
        self.assertEqual(corpo["max_tokens"], 4000)
        self.assertEqual(corpo["output_config"], {"effort": "medium"})
        self.assertEqual(corpo["tools"][0]["name"], "s1_buscar")
        self.assertEqual(corpo["tools"][0]["input_schema"]["type"], "object")
        self.assertEqual(corpo["messages"], [{"role": "user", "content": "Quantos dias?"}])

        segundo = pedidos[1][2]["messages"]
        self.assertEqual(segundo[1], {"role": "assistant", "content": [_tool_use(1)]})
        resultado = segundo[2]
        self.assertEqual(resultado["role"], "user")
        self.assertEqual(resultado["content"][0]["type"], "tool_result")
        self.assertEqual(resultado["content"][0]["tool_use_id"], "tu_1")
        self.assertIn("[1] arq1.pdf", resultado["content"][0]["content"])

    def test_limite_de_cinco_chamadas_e_resposta_forcada(self):
        chamadas = []
        resposta, pedidos = _responder(
            CLAUDE,
            [(200, _claude([_tool_use(i) for i in range(6)], "tool_use")),
             (200, _claude([{"type": "text", "text": "Resposta final."}]))],
            chamadas,
        )
        self.assertEqual(len(chamadas), ai_provider.MAX_TOOL_CALLS)
        resultados = pedidos[1][2]["messages"][-1]["content"]
        self.assertEqual(len(resultados), 6)
        self.assertTrue(resultados[-1]["content"].startswith("ERRO:"))
        self.assertEqual(pedidos[1][2]["tool_choice"], {"type": "none"})
        self.assertEqual(resposta.text, "Resposta final.")

    def test_limite_acabou_e_ia_nao_respondeu(self):
        chamadas = []
        with self.assertRaises(ai_provider.ProviderError) as erro:
            _responder(
                CLAUDE,
                [(200, _claude([_tool_use(i) for i in range(6)], "tool_use")), (200, _claude([]))],
                chamadas,
            )
        self.assertEqual(erro.exception.code, "limite_sem_resposta")
        self.assertEqual(len(chamadas), ai_provider.MAX_TOOL_CALLS)

    def test_resposta_vazia_sem_limite_continua_resposta_vazia(self):
        with self.assertRaises(ai_provider.ProviderError) as erro:
            _responder(CLAUDE, [(200, _claude([_tool_use(1)], "tool_use")), (200, _claude([]))], [])
        self.assertEqual(erro.exception.code, "resposta_vazia")

    def test_ferramenta_inexistente_vira_erro_sem_executar(self):
        chamadas = []
        _, pedidos = _responder(
            CLAUDE,
            [(200, _claude([_tool_use(1, nome="s9_apagar")], "tool_use")),
             (200, _claude([{"type": "text", "text": "Não consegui."}]))],
            chamadas,
        )
        self.assertEqual(chamadas, [])
        self.assertIn("inexistente", pedidos[1][2]["messages"][-1]["content"][0]["content"])

    def test_recusa_e_corte(self):
        resposta, _ = _responder(CLAUDE, [(200, _claude([], "refusal"))], [])
        self.assertTrue(resposta.refused)
        resposta, _ = _responder(CLAUDE, [(200, _claude([{"type": "text", "text": "Parte"}], "max_tokens"))], [])
        self.assertTrue(resposta.truncated)

    def test_troca_de_modelo_le_depois_do_marcador_e_nao_reenvia_o_anterior(self):
        fallback = {"type": "fallback", "from": {"model": "a"}, "to": {"model": "b"}}
        chamadas = []
        resposta, pedidos = _responder(
            CLAUDE,
            [
                (200, _claude([_tool_use(1, nome="s1_listar"), {"type": "thinking", "thinking": "x"}, fallback, _tool_use(2)], "tool_use")),
                (200, _claude([{"type": "text", "text": "ok"}])),
            ],
            chamadas,
        )
        # Só o pedido depois do marcador roda.
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        eco = pedidos[1][2]["messages"][1]["content"]
        self.assertEqual([b["type"] for b in eco], ["fallback", "tool_use"])
        self.assertEqual(eco[1]["id"], "tu_2")
        self.assertEqual(resposta.text, "ok")

    def test_sem_marcador_nada_muda(self):
        chamadas = []
        _, pedidos = _responder(
            CLAUDE,
            [(200, _claude([{"type": "text", "text": "vou buscar"}, _tool_use(1)], "tool_use")),
             (200, _claude([{"type": "text", "text": "ok"}]))],
            chamadas,
        )
        eco = pedidos[1][2]["messages"][1]["content"]
        self.assertEqual([b["type"] for b in eco], ["text", "tool_use"])

    def test_reserva_automatica_vem_do_molde(self):
        _, pedidos = _responder(CLAUDE, [(200, _claude([{"type": "text", "text": "ok"}]))], [])
        _, cabecalhos, corpo = pedidos[0]
        self.assertEqual(cabecalhos["anthropic-beta"], "server-side-fallback-2026-07-01")
        self.assertEqual(corpo["fallbacks"], "default")

        sem_reserva = copy.deepcopy(CLAUDE)
        del sem_reserva["pedido"]["cabecalhos"]["anthropic-beta"]
        del sem_reserva["pedido"]["corpo"]["fallbacks"]
        _, pedidos = _responder(sem_reserva, [(200, _claude([{"type": "text", "text": "ok"}]))], [])
        _, cabecalhos, corpo = pedidos[0]
        self.assertNotIn("anthropic-beta", cabecalhos)
        self.assertNotIn("fallbacks", corpo)

    def test_pedido_de_cache_so_vai_se_a_pessoa_colocar_no_molde(self):
        _, pedidos = _responder(CLAUDE, [(200, _claude([{"type": "text", "text": "ok"}]))], [])
        self.assertNotIn("cache_control", pedidos[0][2])

        com_cache = copy.deepcopy(CLAUDE)
        com_cache["pedido"]["corpo"]["cache_control"] = {"type": "ephemeral"}
        moldes.validar_molde(com_cache)
        _, pedidos = _responder(com_cache, [(200, _claude([{"type": "text", "text": "ok"}]))], [])
        self.assertEqual(pedidos[0][2]["cache_control"], {"type": "ephemeral"})


# ------------------------------------------------------------ OpenAI

def _escolha(message, finish="stop"):
    return {"model": "llama3.1", "choices": [{"message": message, "finish_reason": finish}]}


_CHAMADA = {"id": "c1", "type": "function", "function": {"name": "s1_buscar", "arguments": "{\"texto\": \"férias\"}"}}


class OpenAiTemplateTests(unittest.TestCase):
    def test_volta_com_fonte_sem_chave(self):
        chamadas = []
        resposta, pedidos = _responder(
            OPENAI,
            [(200, _escolha({"role": "assistant", "content": None, "tool_calls": [_CHAMADA]}, "tool_calls")),
             (200, _escolha({"role": "assistant", "content": "São 30 dias [1]."}))],
            chamadas, api_key=None, base_url="http://ia:11434/v1", history=[("user", "oi"), ("assistant", "olá")],
        )
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(resposta.cited_indexes, {0})
        self.assertEqual(resposta.model, "llama3.1")
        url, cabecalhos, corpo = pedidos[0]
        self.assertEqual(url, "http://ia:11434/v1/chat/completions")
        self.assertNotIn("authorization", cabecalhos)
        self.assertNotIn("tool_choice", corpo)
        self.assertEqual(corpo["max_tokens"], 4000)
        self.assertEqual([m["role"] for m in corpo["messages"]], ["system", "user", "assistant", "user"])
        self.assertEqual(corpo["tools"][0]["function"]["name"], "s1_buscar")
        eco = pedidos[1][2]["messages"][4]
        self.assertEqual(eco, {"role": "assistant", "tool_calls": [_CHAMADA]})
        mensagem_tool = pedidos[1][2]["messages"][-1]
        self.assertEqual(mensagem_tool["role"], "tool")
        self.assertEqual(mensagem_tool["tool_call_id"], "c1")
        self.assertIn("[1] arq1.pdf", mensagem_tool["content"])

    def test_parametro_novo_vai_como_esta_no_molde(self):
        gpt5 = copy.deepcopy(OPENAI)
        del gpt5["pedido"]["corpo"]["max_tokens"]
        gpt5["pedido"]["corpo"]["max_completion_tokens"] = 2048
        gpt5["pedido"]["corpo"]["reasoning_effort"] = "low"
        _, pedidos = _responder(gpt5, [(200, _escolha({"role": "assistant", "content": "ok"}))], [])
        corpo = pedidos[0][2]
        self.assertNotIn("max_tokens", corpo)
        self.assertEqual(corpo["max_completion_tokens"], 2048)
        self.assertEqual(corpo["reasoning_effort"], "low")

    def test_resposta_forcada_usa_sem_ferramentas_agora(self):
        muitas = [dict(_CHAMADA, id=f"c{i}") for i in range(6)]
        chamadas = []
        _, pedidos = _responder(
            OPENAI,
            [(200, _escolha({"role": "assistant", "content": None, "tool_calls": muitas}, "tool_calls")),
             (200, _escolha({"role": "assistant", "content": "fim"}))],
            chamadas,
        )
        self.assertEqual(len(chamadas), ai_provider.MAX_TOOL_CALLS)
        self.assertEqual(pedidos[1][2]["tool_choice"], "none")
        self.assertEqual(len([m for m in pedidos[1][2]["messages"] if m["role"] == "tool"]), 6)

    def test_content_filter_e_recusa(self):
        resposta, _ = _responder(OPENAI, [(200, _escolha({"role": "assistant", "content": ""}, "content_filter"))], [])
        self.assertTrue(resposta.refused)

    def test_erro_http_sem_corpo_bruto_e_log_curto_sem_chave(self):
        corpo_erro = {"error": {"message": "Unsupported parameter: 'max_tokens'. Chave chave-falsa " + "x" * 600}}
        with mock.patch.object(ai_provider, "log_event") as log:
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _responder(OPENAI, [(400, corpo_erro)], [])
        self.assertEqual(contexto.exception.code, "pedido_recusado")
        self.assertNotIn("Unsupported", str(contexto.exception))
        mensagem = log.call_args.args[0]
        self.assertIn("HTTP 400", mensagem)
        self.assertIn("Unsupported parameter: 'max_tokens'", mensagem)
        self.assertNotIn("chave-falsa", mensagem)
        self.assertLess(len(mensagem), 420)
        self.assertIs(log.call_args.kwargs["ui_visible"], False)

    def test_mensagem_do_provedor_fica_no_erro_curta_e_sem_chave(self):
        corpo_erro = {"error": {"message": "Unknown parameter: 'model'. Chave chave-falsa " + "x" * 2000}}
        with mock.patch.object(ai_provider, "log_event"):
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _responder(OPENAI, [(400, corpo_erro)], [])
        mensagem = contexto.exception.mensagem
        self.assertIn("HTTP 400: Unknown parameter: 'model'.", mensagem)
        self.assertNotIn("chave-falsa", mensagem)
        self.assertLess(len(mensagem), 620)
        self.assertNotIn("Unknown parameter", str(contexto.exception))

    def test_erro_sem_mensagem_mostra_so_o_status(self):
        with mock.patch.object(ai_provider, "log_event"):
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                _responder(OPENAI, [(400, {"outro": "corpo bruto"})], [])
        self.assertEqual(contexto.exception.mensagem, "HTTP 400")

    def test_erros_http(self):
        for status, codigo in ((401, "chave_invalida"), (403, "sem_permissao"), (404, "modelo_inexistente"),
                               (422, "pedido_recusado"), (418, "provedor_indisponivel")):
            with mock.patch.object(ai_provider, "log_event"):
                with self.assertRaises(ai_provider.ProviderError, msg=status) as contexto:
                    _responder(OPENAI, [(status, {})], [])
            self.assertEqual(contexto.exception.code, codigo)


# ------------------------------------------------------------ molde inventado

MOLDE_INVENTADO = {
    "pedido": {
        "caminho": "/gerar",
        "cabecalhos": {"X-Token": "Token {chave}"},
        "corpo": {
            "modelo": "{{modelo}}",
            "instrucoes": "{{sistema}}",
            "conversa": "{{mensagens}}",
            "funcoes": "{{ferramentas}}",
            "limite": 100,
        },
        "sem_ferramentas_agora": {"funcoes_liberadas": False},
    },
    "mensagens": {
        "usuario": {"autor": "pessoa", "texto": "{{texto}}"},
        "assistente": {"autor": "ia", "texto": "{{texto}}"},
        "assistente_pedindo_fonte": {"autor": "ia", "pedidos": "{{resposta:saida.acoes}}"},
        "resultado_da_fonte": {"ref": "{{id}}", "dados": "{{resultado}}"},
        "resultados_juntos": {"autor": "sistema", "resultados": "{{itens}}"},
    },
    "ferramenta": {"nome": "{{nome}}", "sobre": "{{descricao}}", "entrada": "{{esquema}}"},
    "resposta": {
        "texto": "saida.partes[tipo=texto].valor",
        "pedidos_de_fonte": "saida.acoes",
        "pedido_id": "ref",
        "pedido_nome": "funcao",
        "pedido_argumentos": "entrada",
        "motivo": "saida.fim",
        "motivo_recusa": ["negado"],
        "motivo_corte": ["grande"],
        "modelo": "versao",
    },
}


class CustomTemplateTests(unittest.TestCase):
    def test_molde_inventado_funciona_sem_codigo_novo(self):
        chamadas = []
        resposta, pedidos = _responder(
            MOLDE_INVENTADO,
            [
                (200, {"versao": "v9", "saida": {"fim": "acao", "acoes": [{"ref": "a1", "funcao": "s1_buscar", "entrada": {"texto": "férias"}}]}}),
                (200, {"versao": "v9", "saida": {"fim": "ok", "partes": [{"tipo": "texto", "valor": "São 30 "}, {"tipo": "outro"}, {"tipo": "texto", "valor": "dias [1]."}]}}),
            ],
            chamadas,
        )
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(resposta.text, "São 30 dias [1].")
        self.assertEqual(resposta.model, "v9")
        url, cabecalhos, corpo = pedidos[0]
        self.assertEqual(url, "https://ia.exemplo/v1/gerar")
        self.assertEqual(cabecalhos["x-token"], "Token chave-falsa")
        self.assertEqual(corpo["conversa"], [{"autor": "pessoa", "texto": "Quantos dias?"}])
        self.assertEqual(corpo["funcoes"][0], {"nome": "s1_buscar", "sobre": "Fonte RH, função buscar.", "entrada": ai_provider.TOOL_INPUT_SCHEMA})
        segundo = pedidos[1][2]["conversa"]
        self.assertEqual(segundo[1]["pedidos"][0]["ref"], "a1")
        self.assertEqual(segundo[2]["autor"], "sistema")
        self.assertEqual(segundo[2]["resultados"][0]["ref"], "a1")

    def test_resposta_forcada_mantem_valores_escritos_no_molde(self):
        acoes = [{"ref": f"a{i}", "funcao": "s1_buscar", "entrada": "{\"texto\": \"x\"}"} for i in range(6)]
        chamadas = []
        _, pedidos = _responder(
            MOLDE_INVENTADO,
            [(200, {"saida": {"fim": "acao", "acoes": acoes}}),
             (200, {"saida": {"fim": "ok", "partes": [{"tipo": "texto", "valor": "fim"}]}})],
            chamadas,
        )
        self.assertEqual(chamadas[0], ("s1_buscar", "x"))
        self.assertNotIn("funcoes_liberadas", pedidos[0][2])
        self.assertIs(pedidos[1][2]["funcoes_liberadas"], False)
        self.assertEqual(pedidos[1][2]["limite"], 100)

    def test_sem_ferramentas_no_molde_falha_so_quando_ha_fontes(self):
        simples = copy.deepcopy(MOLDE_INVENTADO)
        for campo in ("assistente_pedindo_fonte", "resultado_da_fonte", "resultados_juntos"):
            del simples["mensagens"][campo]
        del simples["ferramenta"]
        resposta, _ = _responder(simples, [(200, {"saida": {"partes": [{"tipo": "texto", "valor": "oi"}]}})], [], tools=[])
        self.assertEqual(resposta.text, "oi")
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            _responder(simples, [], [])
        self.assertEqual(contexto.exception.code, "molde_incompleto")


# ------------------------------------------------------------ teste de conexão

class ConnectionTestTests(unittest.TestCase):
    def _testar(self, molde, respostas, api_key="chave-falsa"):
        pedidos = []
        ai_provider.testar_conexao(molde, api_key, "modelo-x", "https://ia.exemplo/v1", transport=_transporte(respostas, pedidos))
        return pedidos

    def test_confirma_pedido_de_funcao_pelo_molde(self):
        pedidos = self._testar(OPENAI, [(200, _escolha({"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "eco", "arguments": "{}"}}]}, "tool_calls"))])
        self.assertEqual(pedidos[0][2]["tools"][0]["function"]["name"], "eco")
        self._testar(CLAUDE, [(200, _claude([{"type": "tool_use", "id": "t", "name": "eco", "input": {}}], "tool_use"))])

    def test_diz_o_caminho_que_nao_bateu(self):
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            self._testar(OPENAI, [(200, _escolha({"role": "assistant", "content": "ok"}))])
        self.assertEqual(contexto.exception.code, "molde_sem_pedido")
        self.assertEqual(contexto.exception.detalhe, "choices[0].message.tool_calls")

        errado = copy.deepcopy(OPENAI)
        errado["resposta"]["pedido_nome"] = "function.nome"
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            self._testar(errado, [(200, _escolha({"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "eco", "arguments": "{}"}}]}, "tool_calls"))])
        self.assertEqual(contexto.exception.code, "molde_campo")
        self.assertEqual(contexto.exception.detalhe, "function.nome")


# ------------------------------------------------------------ caminhos e validação

class PathTests(unittest.TestCase):
    def test_ler(self):
        dados = {"a": [{"t": "x", "v": 1}, {"t": "y", "v": 2}, {"t": "x", "v": 3}], "b": {"c": "ok"}}
        self.assertEqual(moldes.ler(dados, "b.c"), "ok")
        self.assertEqual(moldes.ler(dados, "a[1].v"), 2)
        self.assertEqual(moldes.ler(dados, "a[t=x].v"), [1, 3])
        self.assertEqual(moldes.ler(dados, "a[*].t"), ["x", "y", "x"])
        self.assertIsNone(moldes.ler(dados, "a[9].v"))
        self.assertIsNone(moldes.ler(dados, "z.y"))

    def test_caminho_invalido(self):
        for ruim in ("", "a..b", "a[", "a[x]", ".a", "a b"):
            with self.assertRaises(ValueError, msg=ruim):
                moldes.analisar_caminho(ruim)


class ValidationTests(unittest.TestCase):
    def _erro(self, molde):
        with self.assertRaises(moldes.MoldeInvalido) as contexto:
            moldes.validar_molde(molde)
        return str(contexto.exception)

    def test_moldes_prontos_sao_validos(self):
        self.assertEqual(moldes.validar_molde(CLAUDE), CLAUDE)
        self.assertEqual(moldes.validar_molde(OPENAI), OPENAI)
        self.assertEqual(moldes.validar_molde(MOLDE_INVENTADO), MOLDE_INVENTADO)

    def test_regras(self):
        casos = []

        def caso(trocar):
            molde = copy.deepcopy(OPENAI)
            trocar(molde)
            casos.append(molde)

        caso(lambda m: m.pop("resposta"))
        caso(lambda m: m.update(extra={}))
        caso(lambda m: m["pedido"].update(caminho="http://outro/x"))
        caso(lambda m: m["pedido"].update(caminho="/../x"))
        caso(lambda m: m["pedido"]["cabecalhos"].update(Authorization="Bearer sk-colada-aqui"))
        caso(lambda m: m["pedido"]["cabecalhos"].update(Host="x"))
        caso(lambda m: m["pedido"]["cabecalhos"].update({"X-A": "a\r\nb"}))
        caso(lambda m: m["pedido"]["corpo"].update(chave="{chave}"))
        caso(lambda m: m["pedido"]["corpo"].update(model="{{desconhecida}}"))
        caso(lambda m: m["pedido"]["corpo"].update(model="prefixo {{modelo}}"))
        caso(lambda m: m["resposta"].update(texto="a..b"))
        caso(lambda m: m["mensagens"].pop("sistema"))
        caso(lambda m: m["resposta"].update(motivo_recusa="x"))
        caso(lambda m: m["pedido"]["cabecalhos"].update({"api-key": "literal"}))
        caso(lambda m: m["pedido"]["cabecalhos"].update({"authorization": "Bearer {chave}"}))
        caso(lambda m: m["resposta"].pop("pedido_nome"))
        caso(lambda m: m["pedido"]["corpo"].pop("messages"))
        for molde in casos:
            self._erro(molde)

    def test_tamanho_maximo(self):
        medio = copy.deepcopy(OPENAI)
        medio["pedido"]["corpo"]["enorme"] = "x" * 40000
        self.assertEqual(moldes.validar_molde(medio), medio)
        grande = copy.deepcopy(OPENAI)
        grande["pedido"]["corpo"]["enorme"] = "x" * (257 * 1024)
        self.assertIn("256 KB", self._erro(grande))

    def test_mensagem_de_erro_nao_repete_valores(self):
        molde = copy.deepcopy(OPENAI)
        molde["pedido"]["cabecalhos"]["Authorization"] = "Bearer sk-colada-aqui"
        mensagem = self._erro(molde)
        self.assertNotIn("sk-colada-aqui", mensagem)
        self.assertIn("Authorization", mensagem)

    def test_endereco(self):
        self.assertEqual(ai_provider.validar_base_url(" https://api.x/v1/ "), "https://api.x/v1")
        for ruim in ("", "ftp://x", "http://u:p@x/v1", "http://x/v1?a=1", "http://x/v1#f", "http://x:99999/v1"):
            with self.assertRaises(ValueError, msg=ruim):
                ai_provider.validar_base_url(ruim)

    def test_nuvem_pelo_endereco(self):
        self.assertTrue(ai_provider.roda_na_nuvem("https://api.anthropic.com/v1"))
        self.assertTrue(ai_provider.roda_na_nuvem(None))
        for local in ("http://localhost:11434/v1", "http://10.0.0.5/v1", "http://servidor-ia/v1"):
            self.assertFalse(ai_provider.roda_na_nuvem(local), local)


# ------------------------------------------------------------ ? no caminho e chave no endereço

def _com_caminho(caminho):
    molde = copy.deepcopy(OPENAI)
    molde["pedido"]["caminho"] = caminho
    return molde


class QueryPathTests(unittest.TestCase):
    def test_valor_fixo_depois_do_interrogacao(self):
        molde = _com_caminho("/chat/completions?api-version=2024-10-21")
        self.assertEqual(moldes.validar_molde(molde), molde)
        resposta, pedidos = _responder(
            molde, [(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})], [], tools=[]
        )
        self.assertEqual(resposta.text, "ok")
        self.assertEqual(pedidos[0][0], "https://ia.exemplo/v1/chat/completions?api-version=2024-10-21")

    def test_caminhos_ainda_proibidos(self):
        for ruim in ("/x?a=1#f", "/x?a={{modelo}}", "/x?a=b c", "/{chave}?a=1", "/x?a=\\b", "/x?a={outra}"):
            for ligado in (False, True):
                with self.assertRaises(moldes.MoldeInvalido, msg=(ruim, ligado)):
                    moldes.validar_molde(_com_caminho(ruim), chave_no_endereco=ligado)

    def test_chave_no_endereco_so_quando_ligada(self):
        molde = _com_caminho("/chat/completions?key={chave}")
        molde["pedido"]["cabecalhos"] = {}
        with self.assertRaises(moldes.MoldeInvalido) as contexto:
            moldes.validar_molde(molde)
        self.assertIn("chave no endereço", str(contexto.exception))
        self.assertEqual(moldes.validar_molde(molde, chave_no_endereco=True), molde)
        self.assertTrue(moldes.chave_no_endereco(molde))
        self.assertFalse(moldes.chave_no_endereco(OPENAI))

    def test_chave_no_endereco_vai_codificada_e_some_do_log(self):
        molde = _com_caminho("/chat/completions?api-version=1&key={chave}")
        molde["pedido"]["cabecalhos"] = {}
        corpo_erro = {"error": {"message": "chave errada: k+falsa/1 e k%2Bfalsa%2F1"}}
        with mock.patch.object(ai_provider, "log_event") as log:
            with self.assertRaises(ai_provider.ProviderError):
                _responder(molde, [(401, corpo_erro)], [], api_key="k+falsa/1", tools=[])
        mensagem = log.call_args.args[0]
        self.assertNotIn("k+falsa/1", mensagem)
        self.assertNotIn("k%2Bfalsa%2F1", mensagem)
        pedidos = []
        _ = ai_provider.responder(
            template=molde, api_key="k+falsa/1", model="m", base_url="https://ia.exemplo/v1",
            instructions="", history=[], question="Oi?", tools=[], executar=None,
            transport=_transporte([(200, {"choices": [{"message": {"content": "ok"}}]})], pedidos),
        )
        self.assertEqual(pedidos[0][0], "https://ia.exemplo/v1/chat/completions?api-version=1&key=k%2Bfalsa%2F1")

    def test_queda_de_conexao_com_chave_no_endereco_nao_carrega_o_endereco(self):
        import logging

        molde = _com_caminho("/chat/completions?key={chave}")
        molde["pedido"]["cabecalhos"] = {}

        def cair(pedido):
            raise httpx2.ConnectError("falhou em " + str(pedido.url), request=pedido)

        with self.assertLogs(level=logging.DEBUG) as logs, mock.patch.object(ai_provider, "log_event") as log:
            logging.getLogger("teste").debug("inicio")
            with self.assertRaises(ai_provider.ProviderError) as contexto:
                ai_provider.responder(
                    template=molde, api_key="k-falsa-123", model="m", base_url="https://ia.exemplo/v1",
                    instructions="", history=[], question="Oi?", tools=[], executar=None,
                    transport=httpx2.MockTransport(cair),
                )
        erro = contexto.exception
        self.assertEqual(erro.code, "sem_conexao")
        self.assertIsNone(erro.__cause__)
        self.assertTrue(erro.__suppress_context__)
        self.assertNotIn("k-falsa-123", str(erro) + repr(erro) + str(erro.detalhe))
        self.assertNotIn("k-falsa-123", "\n".join(logs.output))
        self.assertNotIn("k-falsa-123", str(log.call_args_list))

    def test_sem_chave_o_parametro_da_chave_nao_vai(self):
        molde = _com_caminho("/chat/completions?api-version=1&key={chave}")
        pedidos = []
        ai_provider.responder(
            template=molde, api_key=None, model="m", base_url="http://localhost:11434/v1",
            instructions="", history=[], question="Oi?", tools=[], executar=None,
            transport=_transporte([(200, {"choices": [{"message": {"content": "ok"}}]})], pedidos),
        )
        self.assertEqual(pedidos[0][0], "http://localhost:11434/v1/chat/completions?api-version=1")

    def test_log_do_httpx2_esconde_o_que_vem_depois_do_interrogacao(self):
        import logging

        registro = logging.LogRecord(
            "httpx2", logging.INFO, __file__, 1, 'HTTP Request: %s %s "%s %d %s"',
            ("POST", "https://ia.exemplo/v1/x?key=k-falsa", "HTTP/1.1", 200, "OK"), None,
        )
        for filtro in logging.getLogger("httpx2").filters:
            filtro.filter(registro)
        self.assertNotIn("k-falsa", registro.getMessage())
        self.assertIn("https://ia.exemplo/v1/x?[oculto]", registro.getMessage())


# ------------------------------------------------------------ limites vindos da configuração

class LimitsTests(unittest.TestCase):
    def test_padrao_e_o_de_antes(self):
        padrao = ai_provider.Limites()
        self.assertEqual(
            (padrao.max_tool_calls, padrao.call_timeout_seconds, padrao.answer_deadline_seconds, padrao.max_response_bytes),
            (5, 120, 150, 5 * 1024 * 1024),
        )

    def test_limite_de_consultas_vem_da_configuracao(self):
        chamadas = []
        pedidos = []
        resposta = ai_provider.responder(
            template=CLAUDE, api_key="chave-falsa", model="m", base_url="https://ia.exemplo/v1",
            instructions="", history=[], question="Oi?", tools=TOOLS,
            executar=_executar_registrando(chamadas),
            transport=_transporte(
                [(200, _claude([_tool_use(i) for i in range(4)], "tool_use")),
                 (200, _claude([{"type": "text", "text": "Fim."}]))],
                pedidos,
            ),
            limites=ai_provider.Limites(max_tool_calls=2),
        )
        self.assertEqual(len(chamadas), 2)
        self.assertEqual(resposta.text, "Fim.")
        self.assertIn("no máximo 2", pedidos[0][2]["system"])

    def test_resposta_grande_demais(self):
        grande = {"choices": [{"message": {"content": "x" * 5000}}]}
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            ai_provider.responder(
                template=OPENAI, api_key="chave-falsa", model="m", base_url="https://ia.exemplo/v1",
                instructions="", history=[], question="Oi?", tools=[], executar=None,
                transport=_transporte([(200, grande)], []),
                limites=ai_provider.Limites(max_response_bytes=1000),
            )
        self.assertEqual(contexto.exception.code, "provedor_indisponivel")

    def test_tempo_de_cada_chamada_respeita_os_limites(self):
        controle = ai_provider._Controle(ai_provider.Limites(call_timeout_seconds=30, answer_deadline_seconds=600))
        self.assertEqual(controle.tempo_da_chamada(), 30)
        controle = ai_provider._Controle(ai_provider.Limites(call_timeout_seconds=900, answer_deadline_seconds=600))
        self.assertLessEqual(controle.tempo_da_chamada(), 600)


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------------------------ ferramentas com campos próprios (MCP)

ESQUEMA_MCP = {
    "type": "object",
    "properties": {"relatorio": {"type": "string"}, "linhas": {"type": "integer"}},
    "required": ["relatorio"],
}


class FerramentaComEsquemaTests(unittest.TestCase):
    TOOLS = [
        ai_provider.ToolSpec("s1_buscar", "Fonte RH, função buscar."),
        ai_provider.ToolSpec("mcp_1_consultar", "Consulta um relatório.", input_schema=ESQUEMA_MCP),
    ]

    def test_ia_recebe_o_esquema_da_ferramenta(self):
        chamadas = []
        _, pedidos = _responder(
            MOLDE_INVENTADO,
            [(200, {"saida": {"fim": "ok", "partes": [{"tipo": "texto", "valor": "ok"}]}})],
            chamadas, tools=self.TOOLS,
        )
        funcoes = pedidos[0][2]["funcoes"]
        self.assertEqual(funcoes[0]["entrada"], ai_provider.TOOL_INPUT_SCHEMA)
        self.assertEqual(funcoes[1]["entrada"], ESQUEMA_MCP)

    def test_argumentos_chegam_como_dicionario(self):
        chamadas = []
        _responder(
            MOLDE_INVENTADO,
            [
                (200, {"saida": {"fim": "acao", "acoes": [
                    {"ref": "a1", "funcao": "mcp_1_consultar", "entrada": {"relatorio": "Vendas", "linhas": 5}},
                    {"ref": "a2", "funcao": "mcp_1_consultar", "entrada": "{\"relatorio\": \"RH\"}"},
                    {"ref": "a3", "funcao": "s1_buscar", "entrada": {"texto": "férias"}},
                ]}}),
                (200, {"saida": {"fim": "ok", "partes": [{"tipo": "texto", "valor": "fim"}]}}),
            ],
            chamadas, tools=self.TOOLS,
        )
        self.assertEqual(chamadas, [
            ("mcp_1_consultar", {"relatorio": "Vendas", "linhas": 5}),
            ("mcp_1_consultar", {"relatorio": "RH"}),
            ("s1_buscar", "férias"),
        ])

    def test_argumentos_invalidos_viram_erro_sem_executar(self):
        chamadas = []
        _, pedidos = _responder(
            MOLDE_INVENTADO,
            [
                (200, {"saida": {"fim": "acao", "acoes": [
                    {"ref": "a1", "funcao": "mcp_1_consultar", "entrada": "não é json"},
                    {"ref": "a2", "funcao": "mcp_1_consultar", "entrada": ["lista"]},
                    {"ref": "a3", "funcao": "mcp_1_consultar", "entrada": {"relatorio": "x" * 70000}},
                ]}}),
                (200, {"saida": {"fim": "ok", "partes": [{"tipo": "texto", "valor": "fim"}]}}),
            ],
            chamadas, tools=self.TOOLS,
        )
        self.assertEqual(chamadas, [])
        resultados = pedidos[1][2]["conversa"][2]["resultados"]
        self.assertEqual(len(resultados), 3)
        for item in resultados:
            self.assertTrue(str(item["dados"]).startswith("ERRO: argumentos"), item)
