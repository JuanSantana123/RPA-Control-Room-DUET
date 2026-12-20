"""Ponte MCP (fonte.py gerado pelo Lion) contra servidores MCP falsos locais.

Nada aqui lê o ambiente real: o filho recebe só SYSTEMROOT e PATH falsos
mais o que o servidor configura na tela.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import textwrap
import threading
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from baboon import mcp_bridge


def _carregar_ponte() -> dict:
    espaco: dict = {"__name__": "fonte"}
    exec(compile(mcp_bridge.fonte_da_ponte(), "fonte.py", "exec"), espaco)
    return espaco


PONTE = _carregar_ponte()

import base64
import struct
import zlib


def _png_pequeno() -> bytes:
    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + bloco(b"IEND", b""))


PNG = _png_pequeno()
PNG_B64 = base64.b64encode(PNG).decode()
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'


def _rodar(config: dict, credencial: dict | None = None) -> dict:
    nome, conteudo = PONTE["baixar"]("mcp", {"config": config, "credencial": credencial or {}})
    assert nome == "mcp.json"
    return json.loads(conteudo.decode("utf-8"))


SERVIDOR_STDIO = textwrap.dedent(
    r'''
    import json, os, sys
    MODO = os.environ.get("FALSO_MODO", "antigo")
    TOOLS = [
        {"name": "somar", "description": "Soma", "inputSchema": {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}},
         "annotations": {"readOnlyHint": True}},
        {"name": "imagem", "description": "Foto", "inputSchema": {"type": "object"}},
        {"name": "falha", "description": "Erro", "inputSchema": {"type": "object"}},
        {"name": "morre", "description": "Cai", "inputSchema": {"type": "object"}},
    ]
    iniciado = False
    def enviar(m):
        sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()
    sys.stderr.write("log qualquer\n"); sys.stderr.flush()
    for linha in sys.stdin:
        m = json.loads(linha)
        metodo, ident = m.get("method"), m.get("id")
        if ident is None:
            continue
        if MODO == "novo":
            meta = (m.get("params") or {}).get("_meta") or {}
            if metodo == "initialize":
                enviar({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "Method not found"}}); continue
            if meta.get("io.modelcontextprotocol/protocolVersion") != "2026-07-28":
                enviar({"jsonrpc": "2.0", "id": ident, "error": {"code": -32022, "message": "x"}}); continue
        elif metodo == "initialize":
            iniciado = True
            versao = os.environ.get("FALSO_VERSAO", m["params"]["protocolVersion"])
            enviar({"jsonrpc": "2.0", "id": ident, "result": {"protocolVersion": versao, "capabilities": {"tools": {}}, "serverInfo": {"name": "falso"}}}); continue
        if metodo == "tools/list":
            cursor = (m.get("params") or {}).get("cursor")
            if cursor is None:
                enviar({"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS[:2], "nextCursor": "p2"}})
            else:
                enviar({"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS[2:]}})
        elif metodo == "tools/call":
            nome = m["params"]["name"]; args = m["params"].get("arguments") or {}
            if nome == "somar":
                enviar({"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text", "text": str(args["a"] + args["b"])}]}})
            elif nome == "imagem":
                enviar({"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "image", "data": "AAAA", "mimeType": "image/png"}, {"type": "resource_link", "uri": "file:///x.txt", "name": "x"}]}})
            elif nome == "falha":
                enviar({"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text", "text": "deu ruim"}], "isError": True}})
            elif nome == "morre":
                sys.exit(3)
            else:
                enviar({"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": "Unknown tool"}})
    '''
)


class _Pasta:
    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.script = self.dir / "servidor_falso.py"
        self.script.write_text(SERVIDOR_STDIO, encoding="utf-8")


def _ambiente_falso() -> dict:
    raiz = os.environ.get("SYSTEMROOT") or r"C:\Windows"
    return {"SYSTEMROOT": raiz, "PATH": os.path.join(raiz, "System32")}


class StdioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pasta = _Pasta()
        self.addCleanup(self.pasta.tmp.cleanup)
        self._env = unittest.mock.patch.dict(os.environ, _ambiente_falso(), clear=True)
        self._env.start()
        self.addCleanup(self._env.stop)

    def _config(self, **extra) -> dict:
        base = {
            "op": "listar",
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-I", str(self.pasta.script)],
            "env": {},
            "timeout": 20,
        }
        base.update(extra)
        return base

    def test_lista_todas_as_paginas_na_versao_antiga(self):
        resultado = _rodar(self._config())
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["protocol_version"], "2025-11-25")
        self.assertEqual([t["name"] for t in resultado["tools"]], ["somar", "imagem", "falha", "morre"])
        self.assertEqual(resultado["tools"][0]["input_schema"]["type"], "object")
        self.assertTrue(resultado["tools"][0]["annotations"]["readOnlyHint"])

    def test_aceita_versao_mais_antiga_que_o_servidor_escolhe(self):
        resultado = _rodar(self._config(env={"FALSO_VERSAO": "2025-03-26"}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["protocol_version"], "2025-03-26")

    def test_servidor_so_da_versao_nova(self):
        resultado = _rodar(self._config(env={"FALSO_MODO": "novo"}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["protocol_version"], "2026-07-28")
        self.assertEqual(len(resultado["tools"]), 4)

    def test_versao_guardada_vai_direto(self):
        resultado = _rodar(self._config(env={"FALSO_MODO": "novo"}, protocol_version="2026-07-28",
                                        op="chamar", tool="somar", arguments={"a": 2, "b": 3}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["texto"], "5")

    def test_chama_ferramenta_com_argumentos(self):
        resultado = _rodar(self._config(op="chamar", tool="somar", arguments={"a": 2, "b": 40}))
        self.assertEqual(resultado, {"ok": True, "texto": "42", "is_error": False, "protocol_version": "2025-11-25"})

    def test_imagem_e_link_viram_texto(self):
        resultado = _rodar(self._config(op="chamar", tool="imagem", arguments={}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertIn("[imagem não suportada]", resultado["texto"])
        self.assertIn("file:///x.txt", resultado["texto"])

    def _servidor_que_devolve(self, conteudo) -> list:
        script = self.pasta.dir / "conteudo.py"
        script.write_text(textwrap.dedent(
            r'''
            import json, sys
            CONTEUDO = json.loads(sys.argv[1])
            for linha in sys.stdin:
                m = json.loads(linha)
                if m.get("id") is None: continue
                if m["method"] == "initialize":
                    r = {"protocolVersion": "2025-11-25", "capabilities": {}, "serverInfo": {"name": "c"}}
                else:
                    r = {"content": CONTEUDO}
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\n"); sys.stdout.flush()
            '''
        ), encoding="utf-8")
        return ["-I", str(script), json.dumps(conteudo)]

    def test_imagem_png_valida_vai_para_o_chat(self):
        args = self._servidor_que_devolve([{"type": "text", "text": "pronto"},
                                           {"type": "image", "mimeType": "image/png", "data": PNG_B64}])
        resultado = _rodar(self._config(args=args, op="chamar", tool="t", arguments={}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["imagens"], ["data:image/png;base64," + PNG_B64])
        self.assertIn("[imagem enviada ao chat]", resultado["texto"])
        self.assertNotIn(PNG_B64, resultado["texto"])

    def test_imagem_invalida_ou_svg_nao_vai_para_o_chat(self):
        args = self._servidor_que_devolve([
            {"type": "image", "mimeType": "image/png", "data": "AAAA"},
            {"type": "image", "mimeType": "image/svg+xml", "data": base64.b64encode(SVG).decode()},
            {"type": "image", "mimeType": "image/jpeg", "data": PNG_B64},
        ])
        resultado = _rodar(self._config(args=args, op="chamar", tool="t", arguments={}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertNotIn("imagens", resultado)
        self.assertEqual(resultado["texto"].count("[imagem não suportada]"), 3)

    def test_no_maximo_quatro_imagens(self):
        imagem = {"type": "image", "mimeType": "image/png", "data": PNG_B64}
        args = self._servidor_que_devolve([imagem] * 6)
        resultado = _rodar(self._config(args=args, op="chamar", tool="t", arguments={}))
        self.assertEqual(len(resultado["imagens"]), 4)

    def test_imagem_que_contem_segredo_e_oculta(self):
        # O segredo falso aparece no base64: a imagem fica estragada e o Lion a descarta.
        pedaco = PNG_B64[8:14]
        args = self._servidor_que_devolve([{"type": "image", "mimeType": "image/png", "data": PNG_B64}])
        resultado = _rodar(self._config(args=args, op="chamar", tool="t", arguments={}), {"env": {"X": pedaco}})
        self.assertNotIn(pedaco, json.dumps(resultado))

    def test_is_error_volta_como_erro_da_ferramenta(self):
        resultado = _rodar(self._config(op="chamar", tool="falha", arguments={}))
        self.assertTrue(resultado["ok"])
        self.assertTrue(resultado["is_error"])
        self.assertEqual(resultado["texto"], "deu ruim")

    def test_ferramenta_desconhecida(self):
        resultado = _rodar(self._config(op="chamar", tool="nao_existe", arguments={}))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "erro_do_servidor")
        self.assertIn("Unknown tool", resultado["mensagem"])

    def test_queda_no_meio_de_acao_e_incerta(self):
        resultado = _rodar(self._config(op="chamar", tool="morre", arguments={}, acts=True))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "acao_incerta")

    def test_queda_no_meio_de_leitura_e_queda(self):
        resultado = _rodar(self._config(op="chamar", tool="morre", arguments={}, acts=False))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "servidor_caiu")

    def test_comando_nao_encontrado(self):
        resultado = _rodar(self._config(command="npx-que-nao-existe", args=["-y", "x"]))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "comando_nao_encontrado")
        self.assertIn("npx-que-nao-existe", resultado["mensagem"])

    def test_segredo_do_cofre_vira_variavel_e_nao_aparece(self):
        script = self.pasta.dir / "eco.py"
        script.write_text(textwrap.dedent(
            r'''
            import json, os, sys
            for linha in sys.stdin:
                m = json.loads(linha)
                if m.get("id") is None: continue
                if m["method"] == "initialize":
                    r = {"protocolVersion": "2025-11-25", "capabilities": {}, "serverInfo": {"name": "e"}}
                elif m["method"] == "tools/call":
                    r = {"content": [{"type": "text", "text": "tem" if os.environ.get("TOKEN_X") == "s3gr3do" else "sem"}]}
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\n"); sys.stdout.flush()
            '''
        ), encoding="utf-8")
        resultado = _rodar(self._config(args=["-I", str(script)], op="chamar", tool="t", arguments={}),
                           {"env": {"TOKEN_X": "s3gr3do"}})
        self.assertEqual(resultado["texto"], "tem")
        self.assertNotIn("s3gr3do", json.dumps(resultado))

    def test_tempo_esgotado(self):
        script = self.pasta.dir / "lento.py"
        script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
        resultado = _rodar(self._config(args=["-I", str(script)], timeout=2))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "tempo_esgotado")


class _Http(BaseHTTPRequestHandler):
    respostas: list = []
    pedidos: list = []
    modo = "json"
    estruturado = None
    icones = None
    downloads: list = []

    def log_message(self, *args):  # silêncio
        pass

    def do_GET(self):
        _Http.downloads.append({"caminho": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
        if self.path == "/lento":
            import time

            time.sleep(3)
        if self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/img.png")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        corpo = SVG if self.path == "/img.svg" else PNG
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Http.pedidos.append({"headers": {k.lower(): v for k, v in self.headers.items()}, "corpo": corpo})
        if _Http.modo == "cloudflare" and "Python-urllib" in (self.headers.get("User-Agent") or ""):
            self.server_version, self.sys_version = "cloudflare", ""
            self.send_response(403)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", "9")
            self.end_headers()
            self.wfile.write(b"<p>bot</p>"[:9])
            return
        if _Http.modo == "bloqueio":
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.headers.get("Authorization") != "Bearer tok-1" and _Http.modo == "auth":
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Bearer resource_metadata="http://x/.well-known/oauth-protected-resource"')
            self.end_headers()
            return
        if "id" not in corpo:
            self.send_response(202)
            self.end_headers()
            return
        metodo = corpo["method"]
        if metodo == "initialize":
            resultado = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "h", "icons": _Http.icones}}
        elif metodo == "tools/list":
            resultado = {"tools": [{"name": "ler", "inputSchema": {"$schema": "x", "properties": {}}}]}
        else:
            resultado = {"content": [{"type": "text", "text": "ok:" + json.dumps(corpo["params"]["arguments"])}]}
            if _Http.estruturado is not None:
                resultado["structuredContent"] = _Http.estruturado
        mensagem = {"jsonrpc": "2.0", "id": corpo["id"], "result": resultado}
        if _Http.modo == "sse" and metodo != "initialize":
            dados = (
                "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "method": "notifications/progress", "params": {}}) + "\n\n"
                "event: message\ndata: " + json.dumps(mensagem) + "\n\n"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
        else:
            dados = json.dumps(mensagem).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        if metodo == "initialize":
            self.send_header("Mcp-Session-Id", "sessao-1")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        _Http.pedidos = []
        _Http.modo = "json"
        _Http.estruturado = None
        _Http.icones = None
        _Http.downloads = []
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Http)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.shutdown)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}/mcp"

    def _config(self, **extra) -> dict:
        base = {"op": "listar", "transport": "http", "url": self.url, "headers": {}, "timeout": 10, "auth": {"mode": "none"}}
        base.update(extra)
        return base

    def test_lista_por_http_json_com_sessao(self):
        resultado = _rodar(self._config())
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["protocol_version"], "2025-06-18")
        self.assertEqual(resultado["tools"][0]["input_schema"], {"type": "object", "properties": {}})
        ultimo = _Http.pedidos[-1]["headers"]
        self.assertEqual(ultimo["mcp-session-id"], "sessao-1")
        self.assertEqual(ultimo["mcp-protocol-version"], "2025-06-18")
        self.assertIn("text/event-stream", ultimo["accept"])

    def _icone_lido(self, icones, **extra):
        _Http.icones = icones
        with self._com_http_liberado():
            resultado = _rodar(self._config(headers={"Authorization": "Bearer falso-123"}, **extra))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(len(resultado["tools"]), 1)
        return resultado.get("icon")

    def _endereco(self, caminho, host="127.0.0.1"):
        return f"http://{host}:{self.servidor.server_address[1]}{caminho}"

    def test_icone_embutido_do_servidor_vem_com_a_lista(self):
        dados = "data:image/png;base64," + PNG_B64
        self.assertEqual(self._icone_lido([{"src": dados, "mimeType": "image/png"}]), dados)
        self.assertEqual(_Http.downloads, [])

    def test_icone_do_mesmo_host_e_baixado_sem_login(self):
        self.assertEqual(self._icone_lido([{"src": self._endereco("/img.png")}]), "data:image/png;base64," + PNG_B64)
        self.assertEqual(len(_Http.downloads), 1)
        self.assertNotIn("authorization", _Http.downloads[0]["headers"])

    def test_icone_de_outro_host_nao_e_baixado(self):
        self.assertIsNone(self._icone_lido([{"src": self._endereco("/img.png", host="localhost")}]))
        self.assertEqual(_Http.downloads, [])

    def test_icone_ruim_e_pulado_e_o_seguinte_vale(self):
        bom = "data:image/png;base64," + PNG_B64
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='x'/>").decode()
        falso = "data:image/png;base64," + base64.b64encode(b"<script>").decode()
        self.assertEqual(self._icone_lido([7, {"src": 3}, {"src": svg}, {"src": falso}, {"src": bom}]), bom)

    def test_icone_grande_ou_lista_estranha_nao_derruba_o_teste(self):
        grande = base64.b64encode(base64.b64decode(PNG_B64) + b"0" * PONTE["MAX_ICONE_BYTES"]).decode()
        self.assertIsNone(self._icone_lido([{"src": "data:image/png;base64," + grande}]))
        self.assertIsNone(self._icone_lido("x"))
        self.assertIsNone(self._icone_lido([{"src": self._endereco("/img.svg")}]))

    def test_icone_da_versao_nova_vem_no_meta_do_resultado(self):
        dados = "data:image/png;base64," + PNG_B64
        sessao = PONTE["_Sessao"](None, {"protocol_version": "2026-07-28"})
        sessao.iniciar()
        resultado = {"tools": [], "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "n", "icons": [{"src": dados}]}}}
        with unittest.mock.patch.object(sessao, "pedir", return_value=resultado):
            sessao.listar()
        self.assertEqual(sessao.info["name"], "n")
        self.assertEqual(sessao.icone(), dados)

    def _imagem_em(self, caminho, host="127.0.0.1", **estruturado):
        porta = self.servidor.server_address[1]
        _Http.estruturado = {"imageUrl": f"http://{host}:{porta}{caminho}", "format": "png", **estruturado}

    def _com_http_liberado(self):
        # Só no teste: o servidor falso é http local; a ponte real exige https.
        return unittest.mock.patch.dict(PONTE, {"ESQUEMAS_DE_IMAGEM": ("https", "http")})

    def test_imageurl_no_mesmo_host_vira_imagem_sem_cabecalhos_do_servidor(self):
        self._imagem_em("/img.png")
        with self._com_http_liberado():
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={},
                                            headers={"Authorization": "Bearer falso-123"}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["imagens"], ["data:image/png;base64," + PNG_B64])
        self.assertIn("[imagem enviada ao chat]", resultado["texto"])
        self.assertEqual(len(_Http.downloads), 1)
        self.assertNotIn("authorization", _Http.downloads[0]["headers"])
        self.assertEqual(_Http.downloads[0]["headers"]["user-agent"], "SAVANNAZ-MCP/1.0")

    def test_imageurl_http_nao_e_baixada(self):
        self._imagem_em("/img.png")
        resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertNotIn("imagens", resultado)
        self.assertEqual(_Http.downloads, [])

    def test_imageurl_de_outro_host_nao_e_baixada(self):
        self._imagem_em("/img.png", host="localhost")
        with self._com_http_liberado():
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}))
        self.assertNotIn("imagens", resultado)
        self.assertEqual(_Http.downloads, [])

    def test_redirecionamento_para_outro_host_e_recusado(self):
        self._imagem_em("/redir")
        with self._com_http_liberado():
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertNotIn("imagens", resultado)
        self.assertEqual([d["caminho"] for d in _Http.downloads], ["/redir"])

    def test_svg_nao_aparece_e_avisa_a_ia(self):
        self._imagem_em("/img.svg", format="svg", mimeType="image/svg+xml")
        with self._com_http_liberado():
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}))
        self.assertNotIn("imagens", resultado)
        self.assertIn("SVG", resultado["texto"])
        self.assertEqual(_Http.downloads, [])

    def test_bytes_svg_disfarcados_nao_viram_imagem(self):
        self._imagem_em("/img.svg")
        with self._com_http_liberado():
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}))
        self.assertNotIn("imagens", resultado)
        self.assertIn("SVG", resultado["texto"])

    def test_download_lento_nao_derruba_a_chamada(self):
        self._imagem_em("/lento")
        with self._com_http_liberado(), unittest.mock.patch.dict(PONTE, {"PRAZO_IMAGEM": 1}):
            resultado = _rodar(self._config(op="chamar", tool="ler", arguments={}, acts=True))
        self.assertTrue(resultado["ok"], resultado)
        self.assertIn("ok:", resultado["texto"])
        self.assertNotIn("imagens", resultado)

    def test_resposta_por_sse(self):
        _Http.modo = "sse"
        resultado = _rodar(self._config(op="chamar", tool="ler", arguments={"q": 1}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["texto"], 'ok:{"q": 1}')

    def test_token_do_cofre_no_cabecalho(self):
        _Http.modo = "auth"
        resultado = _rodar(self._config(auth={"mode": "vault", "header": "Authorization", "prefix": "Bearer "}),
                           {"token": "tok-1"})
        self.assertTrue(resultado["ok"], resultado)

    def test_sem_login_pede_login(self):
        _Http.modo = "auth"
        resultado = _rodar(self._config())
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "precisa_login")

    def test_identifica_o_cliente_e_passa_por_bloqueio_de_robos(self):
        _Http.modo = "cloudflare"
        resultado = _rodar(self._config())
        self.assertTrue(resultado["ok"], resultado)
        agentes = {p["headers"].get("user-agent") for p in _Http.pedidos}
        self.assertEqual(agentes, {PONTE["USER_AGENT"]})
        self.assertTrue(PONTE["USER_AGENT"].startswith("SAVANNAZ"))

    def test_user_agent_da_tela_vale_sobre_o_padrao(self):
        resultado = _rodar(self._config(headers={"User-Agent": "Empresa/2"}))
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual({p["headers"].get("user-agent") for p in _Http.pedidos}, {"Empresa/2"})

    def test_403_do_cloudflare_diz_que_foi_bloqueio(self):
        _Http.modo = "cloudflare"
        resultado = _rodar(self._config(headers={"User-Agent": "Python-urllib/3.12"}))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "sem_permissao")
        self.assertIn("Cloudflare", resultado["mensagem"])
        self.assertNotIn("bot", resultado["mensagem"])

    def test_403_comum_mantem_a_mensagem(self):
        _Http.modo = "bloqueio"
        resultado = _rodar(self._config())
        self.assertEqual(resultado["codigo"], "sem_permissao")
        self.assertEqual(resultado["mensagem"], "O servidor MCP recusou o acesso (HTTP 403).")

    def test_servidor_fora_do_ar(self):
        resultado = _rodar(self._config(url="http://127.0.0.1:9/mcp", timeout=3))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "sem_conexao")


class _Oauth(BaseHTTPRequestHandler):
    """Servidor MCP + servidor de login no mesmo endereço (falsos)."""

    tokens_validos = {"novo-1"}
    pedidos_token: list = []
    agentes_token: list = []
    base = ""

    def log_message(self, *args):
        pass

    def _json(self, status, dados, cabecalhos=None):
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for chave, valor in (cabecalhos or {}).items():
            self.send_header(chave, valor)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/meta/recurso":
            self._json(200, {"resource": _Oauth.base + "/mcp", "authorization_servers": [_Oauth.base + "/as"],
                             "scopes_supported": ["ler"]})
        elif self.path == "/.well-known/oauth-authorization-server/as":
            self._json(200, {"issuer": _Oauth.base + "/as", "authorization_endpoint": _Oauth.base + "/as/authorize",
                             "token_endpoint": _Oauth.base + "/as/token", "code_challenge_methods_supported": ["S256"]})
        else:
            self._json(404, {})

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/as/token":
            from urllib.parse import parse_qs

            campos = {k: v[0] for k, v in parse_qs(corpo.decode()).items()}
            _Oauth.pedidos_token.append(campos)
            _Oauth.agentes_token.append(self.headers.get("User-Agent"))
            if campos.get("refresh_token") == "vencido":
                self._json(400, {"error": "invalid_grant"})
                return
            self._json(200, {"access_token": "novo-1", "refresh_token": "r-2", "expires_in": 3600, "token_type": "Bearer"})
            return
        autorizacao = self.headers.get("Authorization") or ""
        if autorizacao.removeprefix("Bearer ") not in _Oauth.tokens_validos:
            self.send_response(401)
            self.send_header("WWW-Authenticate", f'Bearer resource_metadata="{_Oauth.base}/meta/recurso"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        mensagem = json.loads(corpo)
        if "id" not in mensagem:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if mensagem["method"] == "initialize":
            resultado = {"protocolVersion": "2025-11-25", "capabilities": {}, "serverInfo": {"name": "o"}}
        else:
            resultado = {"content": [{"type": "text", "text": "dados"}]}
        self._json(200, {"jsonrpc": "2.0", "id": mensagem["id"], "result": resultado})


class ImagemPermitidaTests(unittest.TestCase):
    def test_mesmo_host_ou_subdominio_em_https(self):
        permitida = PONTE["_imagem_permitida"]
        self.assertTrue(permitida("https://szum.io/mcp", "https://szum.io/r/1"))
        self.assertTrue(permitida("https://szum.io/mcp", "https://cdn.SZUM.io/r/1"))
        self.assertFalse(permitida("https://szum.io/mcp", "http://szum.io/r/1"))
        self.assertFalse(permitida("https://szum.io/mcp", "https://evilszum.io/r/1"))
        self.assertFalse(permitida("https://szum.io/mcp", "https://szum.io.evil.com/r/1"))
        self.assertFalse(permitida("https://szum.io/mcp", "https://szum.io@evil.com/r/1"))
        self.assertFalse(permitida("https://szum.io/mcp", "data:image/png;base64,AAAA"))
        self.assertFalse(permitida("https://szum.io/mcp", None))


class OauthTests(unittest.TestCase):
    def setUp(self) -> None:
        _Oauth.pedidos_token = []
        _Oauth.agentes_token = []
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Oauth)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.shutdown)
        _Oauth.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"
        self.auth = {"token_endpoint": _Oauth.base + "/as/token", "client_id": "app-1", "scopes": ["ler"]}

    def _config(self, modo, **extra) -> dict:
        base = {"op": "chamar", "transport": "http", "url": _Oauth.base + "/mcp", "headers": {}, "timeout": 10,
                "tool": "t", "arguments": {}, "auth": {"mode": modo, **self.auth}}
        base.update(extra)
        return base

    def test_client_credentials_pega_token_e_nao_devolve_segredo(self):
        resultado = _rodar(self._config("client_credentials"), {"client_secret": "segredo-app"})
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["texto"], "dados")
        self.assertEqual(_Oauth.pedidos_token[0]["grant_type"], "client_credentials")
        self.assertEqual(_Oauth.pedidos_token[0]["client_secret"], "segredo-app")
        self.assertNotIn("segredo-app", json.dumps(resultado))
        self.assertNotIn("tokens_novos", resultado)

    def test_token_vencido_da_pessoa_e_renovado(self):
        resultado = _rodar(self._config("oauth_user"),
                           {"access_token": "velho", "refresh_token": "r-1", "expires_at": 1})
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["tokens_novos"]["access_token"], "novo-1")
        self.assertEqual(resultado["tokens_novos"]["refresh_token"], "r-2")
        self.assertEqual(_Oauth.pedidos_token[0]["refresh_token"], "r-1")
        self.assertNotIn("r-1", json.dumps(resultado))

    def test_401_renova_uma_vez(self):
        resultado = _rodar(self._config("oauth_user"), {"access_token": "recusado", "refresh_token": "r-1"})
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(len(_Oauth.pedidos_token), 1)

    def test_renovacao_recusada_pede_login(self):
        resultado = _rodar(self._config("oauth_user"), {"access_token": "recusado", "refresh_token": "vencido"})
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["codigo"], "precisa_login")

    def test_sem_token_da_pessoa_pede_login(self):
        resultado = _rodar(self._config("oauth_user"), {})
        self.assertEqual(resultado["codigo"], "precisa_login")

    def test_descobre_enderecos_de_login(self):
        resultado = _rodar({"op": "descobrir", "url": _Oauth.base + "/mcp", "timeout": 10})
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["authorization_endpoint"], _Oauth.base + "/as/authorize")
        self.assertEqual(resultado["token_endpoint"], _Oauth.base + "/as/token")
        self.assertEqual(resultado["resource"], _Oauth.base + "/mcp")
        self.assertEqual(resultado["scopes_supported"], ["ler"])
        self.assertTrue(resultado["pkce_s256"])

    def test_pedido_de_token_tambem_se_identifica(self):
        _rodar(self._config("client_credentials"), {"client_secret": "segredo-app"})
        self.assertEqual(_Oauth.agentes_token, [PONTE["USER_AGENT"]])

    def test_troca_codigo_com_pkce(self):
        resultado = _rodar({"op": "token", "timeout": 10, "redirect_uri": "https://lion/agents/mcp/retorno",
                            "auth": {"mode": "oauth_user", **self.auth}},
                           {"code": "c-1", "code_verifier": "v" * 50})
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["tokens_novos"]["access_token"], "novo-1")
        pedido = _Oauth.pedidos_token[0]
        self.assertEqual(pedido["grant_type"], "authorization_code")
        self.assertEqual(pedido["code_verifier"], "v" * 50)
        self.assertEqual(pedido["redirect_uri"], "https://lion/agents/mcp/retorno")
        self.assertNotIn("scope", pedido)


class PacoteTests(unittest.TestCase):
    def test_pacote_passa_na_validacao_das_fontes(self):
        from baboon import sources

        capacidades = sources.validar_pacote(mcp_bridge.pacote_da_ponte())
        self.assertTrue(capacidades["baixar"])

    def test_pacote_e_sempre_o_mesmo(self):
        self.assertEqual(mcp_bridge.pacote_da_ponte(), mcp_bridge.pacote_da_ponte())

    def test_ponte_usa_so_biblioteca_padrao(self):
        import ast

        permitidos = {"json", "os", "queue", "shutil", "socket", "ssl", "subprocess", "sys",
                      "threading", "time", "urllib", "base64", "hashlib"}
        for no in ast.walk(ast.parse(mcp_bridge.fonte_da_ponte())):
            if isinstance(no, ast.Import):
                nomes = [a.name.split(".")[0] for a in no.names]
            elif isinstance(no, ast.ImportFrom):
                nomes = [(no.module or "").split(".")[0]]
            else:
                continue
            self.assertTrue(set(nomes) <= permitidos, nomes)


class _ExecutorLocal:
    """Faz o papel do Cheetah: roda a ponte aqui e devolve cabeçalho + bytes."""

    def __init__(self) -> None:
        self.chamadas: list = []

    def __call__(self, sha256, pedido, timeout, limite_saida, *, age=False):
        self.chamadas.append({"sha256": sha256, "pedido": pedido, "age": age})
        nome, conteudo = PONTE["baixar"](pedido["referencia"], {"config": pedido["config"], "credencial": pedido["credencial"]})
        return json.dumps({"ok": True, "nome": nome, "tamanho": len(conteudo)}).encode() + b"\n" + conteudo


class RodarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._env = unittest.mock.patch.dict(
            os.environ, {**_ambiente_falso(), "SAVANNAZ_ASSISTANTS_STORAGE_DIR": self.tmp.name}, clear=True
        )
        self._env.start()
        self.addCleanup(self._env.stop)
        self.pasta = _Pasta()
        self.addCleanup(self.pasta.tmp.cleanup)

    def test_roda_pela_maquina_com_nome_da_etapa_e_age(self):
        executor = _ExecutorLocal()
        config = {"op": "chamar", "transport": "stdio", "command": sys.executable,
                  "args": ["-I", str(self.pasta.script)], "env": {}, "timeout": 20,
                  "tool": "somar", "arguments": {"a": 1, "b": 1}, "acts": True}
        resultado = mcp_bridge.rodar(config, {}, executor=executor, timeout=30, age=True, funcao="falso/somar")
        self.assertEqual(resultado["texto"], "2")
        chamada = executor.chamadas[0]
        self.assertTrue(chamada["age"])
        self.assertEqual(chamada["pedido"]["funcao"], "falso/somar")
        self.assertEqual(chamada["pedido"]["operacao"], "baixar")
        import hashlib

        self.assertEqual(chamada["sha256"], hashlib.sha256(mcp_bridge.pacote_da_ponte()).hexdigest())

    def test_imagens_grandes_cabem_no_limite_da_resposta(self):
        script = self.pasta.dir / "grandes.py"
        script.write_text(textwrap.dedent(
            r'''
            import base64, json, sys
            png = b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024 - 16)
            imagem = {"type": "image", "mimeType": "image/png", "data": base64.b64encode(png).decode()}
            for linha in sys.stdin:
                m = json.loads(linha)
                if m.get("id") is None: continue
                if m["method"] == "initialize":
                    r = {"protocolVersion": "2025-11-25", "capabilities": {}, "serverInfo": {"name": "g"}}
                else:
                    r = {"content": [{"type": "text", "text": "pronto"}] + [imagem] * 4}
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}) + "\n"); sys.stdout.flush()
            '''
        ), encoding="utf-8")
        executor = _ExecutorLocal()
        config = {"op": "chamar", "transport": "stdio", "command": sys.executable,
                  "args": ["-I", str(script)], "env": {}, "timeout": 30, "tool": "t", "arguments": {}}
        resultado = mcp_bridge.rodar(config, {}, executor=executor, timeout=60, funcao="falso/t")
        self.assertTrue(resultado["ok"], resultado)
        self.assertTrue(1 <= len(resultado["imagens"]) < 4)
        self.assertIn("pronto", resultado["texto"])
        limite = executor.chamadas[0]["pedido"]["limite_bytes"]
        self.assertEqual(limite, mcp_bridge.LIMITE_RESPOSTA_BYTES)
        self.assertLessEqual(len(json.dumps(resultado, ensure_ascii=False).encode()), limite)


if __name__ == "__main__":
    unittest.main()
