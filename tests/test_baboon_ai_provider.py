"""Loop de ferramentas dos Assistentes (modo ferramentas).

Nada aqui chama um provedor real:
    - Claude: o cliente do SDK é trocado por um falso que devolve
      mensagens validadas pelos próprios tipos do SDK;
    - formato OpenAI: httpx2.MockTransport responde /chat/completions.

Cobre: limite de 5 chamadas, resposta final forçada sem ferramentas,
todo tool_use recebe tool_result, ferramenta inexistente, citações
(search_result no Claude, [n] no formato OpenAI), eco do fallback,
erros sem corpo bruto e o teste de conexão do formato OpenAI.
"""

import json
import os
import unittest
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

import httpx2
from anthropic.types.beta import BetaMessage

from baboon import ai_provider


TOOLS = [ai_provider.ToolSpec("s1_buscar", "Fonte RH, função buscar."), ai_provider.ToolSpec("s1_listar", "Lista.")]


def _mensagem(content, stop_reason="end_turn", model="claude-opus-5-5"):
    return BetaMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )


def _tool_use(indice, nome="s1_buscar", texto="férias"):
    return {"type": "tool_use", "id": f"tu_{indice}", "name": nome, "input": {"texto": texto}}


class _ClaudeFalso:
    """Imita client.with_options(...).beta.messages.create."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.beta = self
        self.messages = self

    def with_options(self, **kwargs):
        return self

    def create(self, **kwargs):
        self.pedidos.append(json.loads(json.dumps(kwargs, default=str)))
        return self.respostas.pop(0)


def _executar_registrando(chamadas):
    def executar(nome, texto):
        chamadas.append((nome, texto))
        return ai_provider.ToolOutcome(
            excerpts=[ai_provider.Excerpt(texto=f"trecho {len(chamadas)}", arquivo=f"arq{len(chamadas)}.pdf")]
        )

    return executar


class ClaudeLoopTests(unittest.TestCase):
    def _responder(self, falso, chamadas, tools=TOOLS):
        with mock.patch.object(ai_provider, "_cliente", return_value=falso):
            return ai_provider.responder(
                kind="anthropic", api_key="k", model="claude-opus-5-5", base_url=None,
                instructions="Seja breve.", history=[], question="Quantos dias?",
                tools=tools, executar=_executar_registrando(chamadas),
            )

    def test_chama_ferramenta_e_cita_search_result(self):
        falso = _ClaudeFalso(
            [
                _mensagem([_tool_use(1)], "tool_use"),
                _mensagem(
                    [
                        {
                            "type": "text",
                            "text": "São 30 dias.",
                            "citations": [
                                {
                                    "type": "search_result_location",
                                    "cited_text": "trecho 1",
                                    "search_result_index": 0,
                                    "source": "arq1.pdf",
                                    "title": "arq1.pdf",
                                    "start_block_index": 0,
                                    "end_block_index": 1,
                                }
                            ],
                        }
                    ]
                ),
            ]
        )
        chamadas = []
        resposta = self._responder(falso, chamadas)
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(resposta.text, "São 30 dias.")
        self.assertEqual(resposta.cited_indexes, {0})
        self.assertEqual(resposta.tool_calls, 1)
        # O tool_result volta como search_result citável.
        resultado = falso.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual(resultado["type"], "tool_result")
        self.assertEqual(resultado["tool_use_id"], "tu_1")
        self.assertEqual(resultado["content"][0]["type"], "search_result")
        self.assertTrue(resultado["content"][0]["citations"]["enabled"])
        self.assertIn("Seja breve.", falso.pedidos[0]["system"])

    def test_limite_de_cinco_chamadas_e_resposta_forcada(self):
        # Seis pedidos de ferramenta de uma vez: 5 rodam, o 6º recebe erro.
        falso = _ClaudeFalso(
            [
                _mensagem([_tool_use(i) for i in range(6)], "tool_use"),
                _mensagem([{"type": "text", "text": "Resposta final."}]),
            ]
        )
        chamadas = []
        resposta = self._responder(falso, chamadas)
        self.assertEqual(len(chamadas), ai_provider.MAX_TOOL_CALLS)
        resultados = falso.pedidos[1]["messages"][-1]["content"]
        self.assertEqual(len(resultados), 6)
        self.assertTrue(resultados[-1]["is_error"])
        # Atingido o limite, a próxima chamada proíbe ferramentas.
        self.assertEqual(falso.pedidos[1]["tool_choice"], {"type": "none"})
        self.assertEqual(resposta.text, "Resposta final.")

    def test_ferramenta_inexistente_vira_erro_sem_executar(self):
        falso = _ClaudeFalso(
            [
                _mensagem([_tool_use(1, nome="s9_apagar")], "tool_use"),
                _mensagem([{"type": "text", "text": "Não consegui."}]),
            ]
        )
        chamadas = []
        self._responder(falso, chamadas)
        self.assertEqual(chamadas, [])
        self.assertTrue(falso.pedidos[1]["messages"][-1]["content"][0]["is_error"])

    def test_recusa(self):
        falso = _ClaudeFalso([_mensagem([], "refusal")])
        resposta = self._responder(falso, [])
        self.assertTrue(resposta.refused)

    def test_eco_descarta_tool_use_antes_do_fallback(self):
        blocos = _mensagem(
            [
                _tool_use(1),
                {"type": "fallback", "from": {"model": "claude-opus-5-5"}, "to": {"model": "claude-opus-5"},
                 "trigger": {"type": "refusal", "category": None}},
                {"type": "text", "text": "ok"},
            ]
        ).content
        eco = ai_provider._blocos_para_eco(blocos)
        self.assertEqual([b["type"] for b in eco], ["fallback", "text"])
        self.assertEqual([b.type for b in ai_provider._depois_do_fallback(blocos)], ["text"])


class OpenAiLoopTests(unittest.TestCase):
    def _transporte(self, respostas, pedidos):
        fila = list(respostas)

        def handler(request):
            pedidos.append((str(request.url), dict(request.headers), json.loads(request.content)))
            status, corpo = fila.pop(0)
            return httpx2.Response(status, json=corpo)

        return httpx2.MockTransport(handler)

    def _escolha(self, message, finish="stop"):
        return {"model": "llama3.1", "choices": [{"message": message, "finish_reason": finish}]}

    def test_chama_ferramenta_e_le_citacao_numerada(self):
        pedidos = []
        transporte = self._transporte(
            [
                (200, self._escolha({"role": "assistant", "content": None, "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "s1_buscar", "arguments": "{\"texto\": \"férias\"}"}}
                ]}, "tool_calls")),
                (200, self._escolha({"role": "assistant", "content": "São 30 dias [1]."})),
            ],
            pedidos,
        )
        chamadas = []
        resposta = ai_provider.responder(
            kind="openai_compatible", api_key=None, model="llama3.1", base_url="http://ia:11434/v1",
            instructions="", history=[("user", "oi"), ("assistant", "olá")], question="Quantos dias?",
            tools=TOOLS, executar=_executar_registrando(chamadas), transport=transporte,
        )
        self.assertEqual(chamadas, [("s1_buscar", "férias")])
        self.assertEqual(resposta.cited_indexes, {0})
        url, cabecalhos, corpo = pedidos[0]
        self.assertEqual(url, "http://ia:11434/v1/chat/completions")
        self.assertNotIn("authorization", cabecalhos)
        self.assertEqual(corpo["tool_choice"], "auto")
        self.assertEqual(corpo["messages"][0]["role"], "system")
        mensagem_tool = pedidos[1][2]["messages"][-1]
        self.assertEqual(mensagem_tool["role"], "tool")
        self.assertEqual(mensagem_tool["tool_call_id"], "c1")
        self.assertIn("[1] arq1.pdf", mensagem_tool["content"])

    def test_erro_http_sem_corpo_bruto(self):
        pedidos = []
        transporte = self._transporte([(401, {"error": {"message": "chave sk-vazada inválida"}})], pedidos)
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            ai_provider.responder(
                kind="openai_compatible", api_key="sk-vazada", model="m", base_url="https://api.x/v1",
                instructions="", history=[], question="?", tools=TOOLS,
                executar=_executar_registrando([]), transport=transporte,
            )
        self.assertEqual(contexto.exception.code, "chave_invalida")
        self.assertNotIn("sk-vazada", str(contexto.exception))
        self.assertEqual(pedidos[0][1]["authorization"], "Bearer sk-vazada")

    def test_teste_de_conexao_exige_tool_calling(self):
        sem = self._transporte([(200, self._escolha({"role": "assistant", "content": "ok"}))], [])
        with self.assertRaises(ai_provider.ProviderError) as contexto:
            ai_provider.testar_conexao("openai_compatible", None, "m", "http://ia/v1", transport=sem)
        self.assertEqual(contexto.exception.code, "sem_ferramentas")

        com = self._transporte(
            [(200, self._escolha({"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "eco", "arguments": "{}"}}
            ]}, "tool_calls"))],
            [],
        )
        ai_provider.testar_conexao("openai_compatible", None, "m", "http://ia/v1", transport=com)

    def test_validar_endereco(self):
        self.assertEqual(ai_provider.validar_base_url(" https://api.x/v1/ "), "https://api.x/v1")
        for ruim in ("", "ftp://x", "http://u:p@x/v1", "http://x/v1?a=1", "http://x/v1#f", "http://x:99999/v1"):
            with self.assertRaises(ValueError, msg=ruim):
                ai_provider.validar_base_url(ruim)


if __name__ == "__main__":
    unittest.main()
