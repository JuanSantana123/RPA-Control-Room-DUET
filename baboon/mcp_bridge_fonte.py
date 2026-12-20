"""
Ponte MCP do SAVANNAZ.

Este arquivo NÃO é importado pelo Lion: ele vira o fonte.py de um pacote
de Fonte gerado pelo Lion (baboon.mcp_bridge) e roda no Cheetah, pela
operação "baixar". Só usa a biblioteca padrão do Python.

Entrada (contexto["config"]):
  op: "listar" | "chamar" | "descobrir" | "token" | "renovar"
  transport: "stdio" | "http"
  command, args, env           (stdio)
  url, headers                 (http)
  auth: {mode: none|vault|client_credentials|oauth_user, header, prefix,
         token_endpoint, client_id, scopes, resource}
  timeout, protocol_version, tool, arguments, acts

Segredos (contexto["credencial"]): env, token, client_secret,
access_token, refresh_token, expires_at, code, code_verifier.

Saída: sempre ("mcp.json", JSON). Nunca devolve segredo.
"""

import base64
import json
import os
import queue
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VERSAO_NOVA = "2026-07-28"
VERSAO_INICIAL = "2025-11-25"
VERSOES_ANTIGAS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
CLIENTE = {"name": "savannaz", "version": "1"}
# Sem isso o urllib se apresenta como "Python-urllib/3.x", que proteções
# contra robôs (Cloudflare e outras) recusam com HTTP 403. Um User-Agent
# posto em Cabeçalhos na tela vale sobre este.
USER_AGENT = "SAVANNAZ-MCP/1.0"
LIMITE_TEXTO = 20000
LIMITE_MENSAGEM = 2000
MAX_PAGINAS = 50
MAX_FERRAMENTAS = 500
MAX_DESCRICAO = 1000
# Imagens que vão ao chat: só png/jpeg/webp embutidas, conferidas pelos bytes.
MAX_IMAGENS = 4
LIMITE_RESPOSTA = 10 * 1024 * 1024  # o Lion aceita um pouco mais (mcp_bridge.LIMITE_RESPOSTA_BYTES)
MAX_IMAGEM_BYTES = 2 * 1024 * 1024
ESQUEMAS_DE_IMAGEM = ("https",)
PRAZO_IMAGEM = 15
# Ícone que o próprio servidor manda (serverInfo.icons): só enfeite, pequeno e rápido.
MAX_ICONE_BYTES = 128 * 1024
MAX_ICONES = 5
PRAZO_ICONE = 5
AVISO_IMAGEM = "[imagem enviada ao chat]"
AVISO_SEM_IMAGEM = "[imagem não suportada]"
AVISO_SVG = "[imagem SVG não aparece no chat; gere em PNG para mostrar]"
DICAS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


class _Falha(Exception):
    def __init__(self, codigo, mensagem=""):
        super().__init__(codigo)
        self.codigo = codigo
        self.mensagem = str(mensagem or "")


class _Queda(Exception):
    """A conexão caiu depois que o pedido saiu."""


class _ErroRpc(Exception):
    def __init__(self, erro):
        erro = erro if isinstance(erro, dict) else {}
        super().__init__(str(erro.get("message") or "erro"))
        self.codigo = erro.get("code")
        self.mensagem = str(erro.get("message") or "")


class _HttpRecusado(Exception):
    def __init__(self, status):
        super().__init__(str(status))
        self.status = status


# ============================================================
# ENTRADA DO RUNNER
# ============================================================


def baixar(referencia, contexto=None):
    """Ponte MCP: a resposta vai sempre em mcp.json."""

    contexto = contexto if isinstance(contexto, dict) else {}
    config = contexto.get("config") if isinstance(contexto.get("config"), dict) else {}
    credencial = contexto.get("credencial") if isinstance(contexto.get("credencial"), dict) else {}
    try:
        resultado = _executar(config, credencial)
    except _Falha as falha:
        resultado = {"ok": False, "codigo": falha.codigo, "mensagem": falha.mensagem[:LIMITE_MENSAGEM]}
    except Exception as erro:  # noqa: BLE001 - nunca deixa a ponte sem resposta
        resultado = {"ok": False, "codigo": "erro_interno", "mensagem": type(erro).__name__}
    while True:
        texto = json.dumps(resultado, ensure_ascii=False)
        texto = _ocultar(texto, credencial, resultado.get("tokens_novos"))
        dados = texto.encode("utf-8")
        imagens = resultado.get("imagens")
        if len(dados) <= LIMITE_RESPOSTA or not imagens:
            return "mcp.json", dados
        # Imagem é um extra: sai a última até a resposta caber no limite do Lion.
        imagens.pop()
        if not imagens:
            resultado.pop("imagens")


def mcp(pergunta, contexto=None):
    """Ponte MCP do SAVANNAZ (uso interno)."""

    return "Use a operação baixar."


def _segredos(credencial):
    valores = []

    def juntar(valor):
        if isinstance(valor, str) and len(valor) >= 4:
            valores.append(valor)
        elif isinstance(valor, dict):
            for item in valor.values():
                juntar(item)
        elif isinstance(valor, list):
            for item in valor:
                juntar(item)

    juntar(credencial)
    return sorted(set(valores), key=len, reverse=True)


def _ocultar(texto, credencial, tokens_novos):
    # Os tokens novos precisam voltar ao Lion: só o resto é ocultado.
    manter = set(_segredos(tokens_novos or {}))
    for segredo in _segredos(credencial):
        if segredo in manter:
            continue
        for forma in (segredo, json.dumps(segredo)[1:-1]):
            texto = texto.replace(forma, "[oculto]")
    return texto


def _executar(config, credencial):
    op = config.get("op")
    prazo = time.monotonic() + _numero(config.get("timeout"), 60, 1, 3600)
    if op == "descobrir":
        return _descobrir(config, prazo)
    if op == "token":
        return _trocar_codigo(config, credencial, prazo)
    if op == "renovar":
        return _renovar(config, credencial, prazo, obrigatorio=True)
    if op not in ("listar", "chamar"):
        raise _Falha("operacao_invalida", "Operação desconhecida.")

    autenticacao = _Autenticacao(config, credencial, prazo)
    transporte = _abrir_transporte(config, credencial, autenticacao, prazo)
    try:
        sessao = _Sessao(transporte, config)
        try:
            sessao.iniciar()
        except _Queda:
            raise _Falha("servidor_caiu", "O servidor MCP fechou a conexão antes de responder.") from None
        if op == "listar":
            resultado = {
                "ok": True,
                "protocol_version": sessao.versao,
                "tools": sessao.listar(),
                "server_info": sessao.info,
                "icon": sessao.icone(),
            }
        else:
            resultado = sessao.chamar(config.get("tool"), config.get("arguments"), bool(config.get("acts")))
            resultado["protocol_version"] = sessao.versao
    finally:
        transporte.fechar()
    if autenticacao.tokens_novos:
        resultado["tokens_novos"] = autenticacao.tokens_novos
    return resultado


def _numero(valor, padrao, minimo, maximo):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return padrao
    if numero != numero:
        return padrao
    return max(minimo, min(maximo, numero))


def _restante(prazo):
    falta = prazo - time.monotonic()
    if falta <= 0:
        raise _Falha("tempo_esgotado", "O servidor MCP não respondeu no tempo limite.")
    return falta


# ============================================================
# SESSÃO MCP (VERSÕES)
# ============================================================


class _Sessao:
    def __init__(self, transporte, config):
        self.transporte = transporte
        self.config = config
        self.versao = None
        self.info = {}
        self.icones = []
        self.proximo_id = 0
        self.agindo = False

    def _id(self):
        self.proximo_id += 1
        return self.proximo_id

    def _meta(self, params):
        if self.versao != VERSAO_NOVA:
            return params
        params = dict(params or {})
        params["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": VERSAO_NOVA,
            "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": CLIENTE,
        }
        return params

    def pedir(self, metodo, params, nome=None):
        resultado = self.transporte.pedir(
            {"jsonrpc": "2.0", "id": self._id(), "method": metodo, "params": self._meta(params)},
            self.versao,
            nome,
        )
        if not isinstance(resultado, dict):
            raise _Falha("resposta_invalida", "O servidor MCP devolveu uma resposta inválida.")
        if resultado.get("resultType") == "input_required":
            raise _Falha("precisa_entrada", "O servidor MCP pediu uma informação extra, o que não é suportado.")
        return resultado

    def iniciar(self):
        guardada = self.config.get("protocol_version")
        if guardada == VERSAO_NOVA:
            self.versao = VERSAO_NOVA
            return
        pedida = guardada if guardada in VERSOES_ANTIGAS else VERSAO_INICIAL
        try:
            resultado = self.pedir(
                "initialize",
                {"protocolVersion": pedida, "capabilities": {}, "clientInfo": CLIENTE},
            )
        except (_ErroRpc, _HttpRecusado):
            # Servidor sem initialize: fala a versão nova.
            self.versao = VERSAO_NOVA
            return
        versao = resultado.get("protocolVersion")
        if versao not in VERSOES_ANTIGAS:
            raise _Falha("versao_incompativel", "O servidor MCP usa uma versão não suportada: " + str(versao)[:40])
        self.versao = versao
        self.transporte.versao_combinada(versao)
        self._guardar_info(resultado.get("serverInfo"))
        self.transporte.notificar(
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, self.versao
        )

    def _guardar_info(self, info):
        if isinstance(info, dict):
            self.info = {
                "name": str(info.get("name") or "")[:200],
                "version": str(info.get("version") or "")[:80],
            }
            icones = info.get("icons")
            if isinstance(icones, list):
                self.icones = [i["src"] for i in icones if isinstance(i, dict) and isinstance(i.get("src"), str)]

    def icone(self):
        """data: URI do primeiro ícone png/jpeg/webp que servir. Endereço, só do mesmo host. Nunca derruba o teste."""

        for src in self.icones[:MAX_ICONES]:
            try:
                if src[:5].lower() == "data:":
                    cabecalho, _, dados = src.partition(",")
                    mime, _, codificacao = cabecalho[5:].lower().partition(";")
                    if codificacao != "base64" or len(dados) > (MAX_ICONE_BYTES * 4) // 3 + 4:
                        continue
                    imagem = _imagem_embutida({"mimeType": mime, "data": dados}, ())
                elif isinstance(self.transporte, _Http) and _imagem_permitida(self.transporte.url, src):
                    imagem = _baixar_imagem(self.transporte.url, src, self.config, MAX_ICONE_BYTES, PRAZO_ICONE)
                else:
                    continue
            except Exception:  # noqa: BLE001 - sem ícone, a tela usa o genérico
                continue
            if imagem and imagem != "svg":
                return imagem
        return None

    def listar(self):
        ferramentas = []
        cursor = None
        for _ in range(MAX_PAGINAS):
            params = {"cursor": cursor} if cursor else {}
            resultado = self._rpc("tools/list", params)
            meta = resultado.get("_meta")
            if not self.info and isinstance(meta, dict):
                self._guardar_info(meta.get("io.modelcontextprotocol/serverInfo"))
            for item in resultado.get("tools") or []:
                normal = _ferramenta(item)
                if normal and len(ferramentas) < MAX_FERRAMENTAS:
                    ferramentas.append(normal)
            cursor = resultado.get("nextCursor")
            if not isinstance(cursor, str) or not cursor:
                break
        return ferramentas

    def chamar(self, nome, argumentos, age):
        if not isinstance(nome, str) or not nome:
            raise _Falha("ferramenta_invalida", "Ferramenta não informada.")
        if not isinstance(argumentos, dict):
            argumentos = {}
        self.agindo = age
        resultado = self._rpc("tools/call", {"name": nome, "arguments": argumentos}, nome)
        texto, imagens = _conteudo_do_resultado(resultado)
        extra = self._imagem_do_endereco(resultado, imagens)
        if extra:
            texto = (texto + "\n" + extra) if texto else extra
        saida = {"ok": True, "texto": texto, "is_error": bool(resultado.get("isError"))}
        if imagens:
            saida["imagens"] = imagens
        return saida

    def _imagem_do_endereco(self, resultado, imagens):
        """Baixa a imageUrl do resultado (só do mesmo host do MCP). Nunca derruba a chamada."""

        estruturado = resultado.get("structuredContent")
        if not isinstance(estruturado, dict) or not isinstance(self.transporte, _Http):
            return ""
        endereco = estruturado.get("imageUrl")
        if not isinstance(endereco, str) or len(imagens) >= MAX_IMAGENS:
            return ""
        tipo = " ".join(str(estruturado.get(c) or "") for c in ("format", "mimeType")).lower()
        if "svg" in tipo:
            return AVISO_SVG
        if not _imagem_permitida(self.transporte.url, endereco):
            return ""
        try:
            imagem = _baixar_imagem(self.transporte.url, endereco, self.config)
        except Exception:  # noqa: BLE001 - a ação já rodou: a imagem é só um extra
            return ""
        if imagem == "svg":
            return AVISO_SVG
        if imagem:
            imagens.append(imagem)
            return AVISO_IMAGEM
        return ""

    def _rpc(self, metodo, params, nome=None):
        try:
            return self.pedir(metodo, params, nome)
        except _ErroRpc as erro:
            raise _Falha("erro_do_servidor", erro.mensagem or "O servidor MCP recusou o pedido.") from None
        except _HttpRecusado as erro:
            raise _Falha("erro_do_servidor", "O servidor MCP respondeu HTTP " + str(erro.status) + ".") from None
        except _Queda:
            if self.agindo:
                raise _Falha(
                    "acao_incerta",
                    "A conexão caiu e não sei se a ação foi feita. Confira no sistema antes de tentar de novo.",
                ) from None
            raise _Falha("servidor_caiu", "O servidor MCP fechou a conexão antes de responder.") from None
        except _Falha as falha:
            if falha.codigo == "tempo_esgotado" and self.agindo:
                raise _Falha(
                    "acao_incerta",
                    "O servidor MCP não respondeu no tempo limite e não sei se a ação foi feita. "
                    "Confira no sistema antes de tentar de novo.",
                ) from None
            raise


def _ferramenta(item):
    if not isinstance(item, dict):
        return None
    nome = item.get("name")
    if not isinstance(nome, str) or not nome.strip() or len(nome) > 128:
        return None
    esquema = item.get("inputSchema")
    esquema = dict(esquema) if isinstance(esquema, dict) else {}
    esquema.pop("$schema", None)
    esquema["type"] = "object"
    anotacoes = item.get("annotations") if isinstance(item.get("annotations"), dict) else {}
    dicas = {chave: anotacoes[chave] for chave in DICAS if isinstance(anotacoes.get(chave), bool)}
    return {
        "name": nome,
        "title": str(item.get("title") or anotacoes.get("title") or "")[:200],
        "description": str(item.get("description") or "")[:MAX_DESCRICAO],
        "input_schema": esquema,
        "annotations": dicas,
    }


def _texto_do_resultado(resultado):
    return _conteudo_do_resultado(resultado)[0]


def _tipo_da_imagem(bruto):
    if bruto.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if bruto.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP":
        return "webp"
    inicio = bruto[:512].lstrip().lower()
    if inicio.startswith(b"<svg") or (inicio.startswith(b"<?xml") and b"<svg" in inicio):
        return "svg"
    return None


def _imagem_embutida(item, ja):
    """data: URI da imagem do MCP, se for png/jpeg/webp de verdade e couber; senão None."""

    if len(ja) >= MAX_IMAGENS:
        return None
    mime = str(item.get("mimeType") or "").lower()
    dados = item.get("data")
    if mime not in ("image/png", "image/jpeg", "image/webp") or not isinstance(dados, str):
        return None
    if len(dados) > (MAX_IMAGEM_BYTES * 4) // 3 + 4:
        return None
    try:
        bruto = base64.b64decode(dados, validate=True)
    except ValueError:  # binascii.Error é ValueError
        return None
    if not bruto or len(bruto) > MAX_IMAGEM_BYTES or "image/" + (_tipo_da_imagem(bruto) or "") != mime:
        return None
    return "data:" + mime + ";base64," + base64.b64encode(bruto).decode("ascii")


def _conteudo_do_resultado(resultado):
    partes = []
    imagens = []
    for item in resultado.get("content") or []:
        if not isinstance(item, dict):
            continue
        tipo = item.get("type")
        if tipo == "text":
            partes.append(str(item.get("text") or ""))
        elif tipo == "image":
            imagem = _imagem_embutida(item, imagens)
            if imagem:
                imagens.append(imagem)
                partes.append(AVISO_IMAGEM)
            else:
                partes.append(AVISO_SEM_IMAGEM)
        elif tipo == "audio":
            partes.append("[áudio não suportado]")
        elif tipo == "resource_link":
            partes.append("[link: " + str(item.get("uri") or "")[:500] + "]")
        elif tipo == "resource":
            recurso = item.get("resource") if isinstance(item.get("resource"), dict) else {}
            if isinstance(recurso.get("text"), str):
                partes.append(recurso["text"])
            else:
                partes.append("[arquivo não suportado: " + str(recurso.get("uri") or "")[:500] + "]")
    texto = "\n".join(partes)
    if not texto and resultado.get("structuredContent") is not None:
        texto = json.dumps(resultado.get("structuredContent"), ensure_ascii=False)
    if len(texto) > LIMITE_TEXTO:
        texto = texto[:LIMITE_TEXTO] + "\n[resposta cortada]"
    return texto, imagens


# ============================================================
# TRANSPORTES
# ============================================================


def _abrir_transporte(config, credencial, autenticacao, prazo):
    transporte = config.get("transport")
    if transporte == "stdio":
        return _Stdio(config, credencial, prazo)
    if transporte == "http":
        return _Http(config, autenticacao, prazo)
    raise _Falha("transporte_invalido", "Transporte desconhecido.")


def _texto_do_ambiente(valores):
    if not isinstance(valores, dict):
        return {}
    return {str(chave): str(valor) for chave, valor in valores.items() if isinstance(chave, str) and chave}


class _Stdio:
    def __init__(self, config, credencial, prazo):
        self.prazo = prazo
        comando = config.get("command")
        if not isinstance(comando, str) or not comando.strip():
            raise _Falha("comando_nao_encontrado", "Comando do servidor MCP não informado.")
        argumentos = [str(item) for item in (config.get("args") or []) if item is not None]
        ambiente = dict(os.environ)
        ambiente.update(_texto_do_ambiente(config.get("env")))
        ambiente.update(_texto_do_ambiente(credencial.get("env")))
        executavel = self._resolver(comando.strip(), ambiente.get("PATH") or ambiente.get("Path") or "")
        opcoes = {}
        if sys.platform == "win32":
            opcoes["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.processo = subprocess.Popen(  # noqa: S603 - comando configurado pelo administrador
                [executavel, *argumentos],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=ambiente,
                **opcoes,
            )
        except OSError as erro:
            raise _Falha(
                "comando_nao_encontrado", "Não consegui abrir " + comando[:200] + ": " + type(erro).__name__
            ) from None
        self.fila = queue.Queue()
        threading.Thread(target=self._ler, daemon=True).start()

    @staticmethod
    def _resolver(comando, caminho):
        if os.path.dirname(comando):
            if os.path.isfile(comando):
                return comando
        else:
            achado = shutil.which(comando, path=caminho)
            if achado:
                return achado
        raise _Falha("comando_nao_encontrado", "Comando não encontrado nesta máquina: " + comando[:200])

    def _ler(self):
        try:
            for linha in self.processo.stdout:
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    self.fila.put(json.loads(linha.decode("utf-8")))
                except (UnicodeDecodeError, ValueError):
                    continue
        except (OSError, ValueError):
            pass
        self.fila.put(None)

    def versao_combinada(self, versao):
        pass

    def _escrever(self, mensagem):
        try:
            self.processo.stdin.write((json.dumps(mensagem) + "\n").encode("utf-8"))
            self.processo.stdin.flush()
        except (OSError, ValueError):
            raise _Queda() from None

    def notificar(self, mensagem, versao):
        self._escrever(mensagem)

    def pedir(self, mensagem, versao, nome):
        self._escrever(mensagem)
        while True:
            try:
                recebida = self.fila.get(timeout=_restante(self.prazo))
            except queue.Empty:
                raise _Falha("tempo_esgotado", "O servidor MCP não respondeu no tempo limite.") from None
            if recebida is None:
                self.fila.put(None)
                raise _Queda()
            resposta = _resposta_para(recebida, mensagem["id"], self._escrever)
            if resposta is not None:
                return resposta

    def fechar(self):
        try:
            self.processo.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self.processo.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.processo.kill()
            try:
                self.processo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass


def _resposta_para(mensagem, ident, responder=None):
    """Devolve o result da resposta com esse id; None para outras mensagens."""

    if not isinstance(mensagem, dict):
        return None
    if "method" in mensagem:
        # Pedido do servidor: responde ping e recusa o resto.
        if "id" in mensagem and responder is not None:
            if mensagem.get("method") == "ping":
                responder({"jsonrpc": "2.0", "id": mensagem["id"], "result": {}})
            else:
                responder(
                    {"jsonrpc": "2.0", "id": mensagem["id"], "error": {"code": -32601, "message": "Method not found"}}
                )
        return None
    if mensagem.get("id") != ident:
        return None
    if "error" in mensagem:
        raise _ErroRpc(mensagem.get("error"))
    return mensagem.get("result")


class _Http:
    def __init__(self, config, autenticacao, prazo):
        url = config.get("url")
        if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            raise _Falha("url_invalida", "Endereço do servidor MCP inválido.")
        self.url = url
        self.prazo = prazo
        self.autenticacao = autenticacao
        self.cabecalhos = {
            str(chave): str(valor)
            for chave, valor in (config.get("headers") or {}).items()
            if isinstance(chave, str) and chave
        }
        self.sessao = None
        self.versao = None
        self.abridor = _abridor(config)

    def versao_combinada(self, versao):
        self.versao = versao

    def _montar(self, mensagem, versao, nome):
        cabecalhos = dict(self.cabecalhos)
        cabecalhos["Content-Type"] = "application/json"
        cabecalhos["Accept"] = "application/json, text/event-stream"
        if versao or self.versao:
            cabecalhos["MCP-Protocol-Version"] = versao or self.versao
        if self.sessao:
            cabecalhos["Mcp-Session-Id"] = self.sessao
        if versao == VERSAO_NOVA:
            cabecalhos["Mcp-Method"] = str(mensagem.get("method") or "")
            if nome:
                cabecalhos["Mcp-Name"] = nome
        cabecalhos.update(self.autenticacao.cabecalhos())
        return urllib.request.Request(
            self.url, data=json.dumps(mensagem).encode("utf-8"), headers=cabecalhos, method="POST"
        )

    def _enviar(self, mensagem, versao, nome, *, de_novo=True):
        try:
            return self.abridor.open(self._montar(mensagem, versao, nome), timeout=_restante(self.prazo))
        except urllib.error.HTTPError as erro:
            if erro.code == 401:
                erro.close()
                if de_novo and self.autenticacao.renovar_depois_de_401():
                    return self._enviar(mensagem, versao, nome, de_novo=False)
                raise _Falha("precisa_login", "O servidor MCP pediu login.") from None
            if erro.code == 403:
                servidores = (erro.headers.get_all("Server") or []) if erro.headers else []
                bloqueio = any("cloudflare" in str(nome).lower() for nome in servidores)
                erro.close()
                if bloqueio:
                    raise _Falha(
                        "sem_permissao",
                        "O servidor MCP recusou o acesso (HTTP 403, bloqueio do Cloudflare do servidor).",
                    ) from None
                raise _Falha("sem_permissao", "O servidor MCP recusou o acesso (HTTP 403).") from None
            corpo = _ler_limitado(erro)
            try:
                dados = json.loads(corpo.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                dados = None
            if isinstance(dados, dict) and isinstance(dados.get("error"), dict):
                raise _ErroRpc(dados["error"]) from None
            raise _HttpRecusado(erro.code) from None
        except _Falha:
            raise
        except (socket.timeout, TimeoutError):
            raise _Falha("tempo_esgotado", "O servidor MCP não respondeu no tempo limite.") from None
        except urllib.error.URLError as erro:
            motivo = erro.reason
            if isinstance(motivo, (socket.timeout, TimeoutError)):
                raise _Falha("tempo_esgotado", "O servidor MCP não respondeu no tempo limite.") from None
            if isinstance(motivo, ssl.SSLError):
                raise _Falha("sem_conexao", "Falha no certificado ou na conexão segura com o servidor MCP.") from None
            raise _Falha("sem_conexao", "Não consegui conectar ao servidor MCP.") from None
        except (ConnectionError, OSError):
            raise _Queda() from None

    def notificar(self, mensagem, versao):
        resposta = self._enviar(mensagem, versao, None)
        resposta.close()

    def pedir(self, mensagem, versao, nome):
        resposta = self._enviar(mensagem, versao, nome)
        try:
            sessao = resposta.headers.get("Mcp-Session-Id")
            if sessao and versao != VERSAO_NOVA:
                self.sessao = sessao
            tipo = (resposta.headers.get("Content-Type") or "").lower()
            if "text/event-stream" in tipo:
                return self._ler_sse(resposta, mensagem["id"])
            corpo = _ler_limitado(resposta)
        except (socket.timeout, TimeoutError):
            raise _Falha("tempo_esgotado", "O servidor MCP não respondeu no tempo limite.") from None
        except (ConnectionError, OSError):
            raise _Queda() from None
        finally:
            resposta.close()
        try:
            dados = json.loads(corpo.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise _Falha("resposta_invalida", "O servidor MCP devolveu uma resposta inválida.") from None
        for item in dados if isinstance(dados, list) else [dados]:
            resultado = _resposta_para(item, mensagem["id"])
            if resultado is not None:
                return resultado
        raise _Falha("resposta_invalida", "O servidor MCP não respondeu ao pedido.")

    def _ler_sse(self, resposta, ident):
        dados = []
        total = 0
        while True:
            _restante(self.prazo)
            linha = resposta.readline()
            if not linha:
                raise _Queda()
            total += len(linha)
            if total > 60 * 1024 * 1024:
                raise _Falha("resposta_grande", "A resposta do servidor MCP passou do limite.")
            linha = linha.decode("utf-8", "replace").rstrip("\r\n")
            if linha.startswith("data:"):
                dados.append(linha[5:].lstrip(" "))
                continue
            if linha:
                continue
            if not dados:
                continue
            bloco = "\n".join(dados)
            dados = []
            try:
                mensagem = json.loads(bloco)
            except ValueError:
                continue
            resultado = _resposta_para(mensagem, ident)
            if resultado is not None:
                return resultado

    def fechar(self):
        pass


def _ler_limitado(resposta, limite=60 * 1024 * 1024):
    corpo = resposta.read(limite + 1)
    if len(corpo) > limite:
        raise _Falha("resposta_grande", "A resposta do servidor MCP passou do limite.")
    return corpo


def _imagem_permitida(url_mcp, endereco):
    """Só baixa imagem do mesmo host do servidor MCP (ou subdomínio), pelo esquema permitido."""

    if not isinstance(url_mcp, str) or not isinstance(endereco, str):
        return False
    try:
        alvo = urllib.parse.urlsplit(endereco)
        base = urllib.parse.urlsplit(url_mcp)
        host, host_base = (alvo.hostname or "").lower(), (base.hostname or "").lower()
    except ValueError:
        return False
    if alvo.scheme not in ESQUEMAS_DE_IMAGEM or not host or not host_base:
        return False
    return host == host_base or host.endswith("." + host_base)


class _RedirecionarSoNoMesmoHost(urllib.request.HTTPRedirectHandler):
    def __init__(self, url_mcp):
        super().__init__()
        self.url_mcp = url_mcp

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _imagem_permitida(self.url_mcp, newurl):
            raise _Falha("imagem_recusada", "Redirecionamento da imagem para outro endereço.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _baixar_imagem(url_mcp, endereco, config, limite=MAX_IMAGEM_BYTES, prazo=None):
    """Baixa a imagem sem os cabeçalhos do servidor (nem login). Devolve data: URI, "svg" ou None."""

    abridor = _abridor(config, _RedirecionarSoNoMesmoHost(url_mcp))
    pedido = urllib.request.Request(endereco, headers={"Accept": "image/png, image/jpeg, image/webp"})
    with abridor.open(pedido, timeout=prazo or PRAZO_IMAGEM) as resposta:
        bruto = resposta.read(limite + 1)
    if not bruto or len(bruto) > limite:
        return None
    tipo = _tipo_da_imagem(bruto)
    if tipo == "svg":
        return "svg"
    if tipo is None:
        return None
    return "data:image/" + tipo + ";base64," + base64.b64encode(bruto).decode("ascii")


def _abridor(config, *extras):
    ambiente = _texto_do_ambiente(config.get("env"))
    proxies = {}
    for chave, esquema in (("HTTPS_PROXY", "https"), ("HTTP_PROXY", "http")):
        valor = ambiente.get(chave) or ambiente.get(chave.lower())
        if valor:
            proxies[esquema] = valor
    if proxies:
        abridor = urllib.request.build_opener(urllib.request.ProxyHandler(proxies), *extras)
    else:
        abridor = urllib.request.build_opener(*extras)
    abridor.addheaders = [("User-agent", USER_AGENT)]
    return abridor


# ============================================================
# AUTENTICAÇÃO
# ============================================================


class _Autenticacao:
    def __init__(self, config, credencial, prazo):
        auth = config.get("auth") if isinstance(config.get("auth"), dict) else {}
        self.config = config
        self.auth = auth
        self.modo = auth.get("mode") or "none"
        self.credencial = credencial
        self.prazo = prazo
        self.tokens_novos = None
        self.token = None

    def cabecalhos(self):
        if self.modo == "none":
            return {}
        if self.modo == "vault":
            valor = self.credencial.get("token")
            if not isinstance(valor, str) or not valor:
                raise _Falha("precisa_login", "A credencial do cofre não tem o valor do token.")
            nome = str(self.auth.get("header") or "Authorization")
            prefixo = self.auth.get("prefix")
            prefixo = "Bearer " if prefixo is None else str(prefixo)
            return {nome: prefixo + valor}
        if self.modo == "client_credentials":
            if self.token is None:
                self.token = _pedir_token(
                    self.auth,
                    self.credencial,
                    {"grant_type": "client_credentials"},
                    self.prazo,
                    self.config,
                )["access_token"]
            return {"Authorization": "Bearer " + self.token}
        if self.modo == "oauth_user":
            if self.token is None:
                self.token = self._token_da_pessoa()
            return {"Authorization": "Bearer " + self.token}
        raise _Falha("auth_invalida", "Forma de login desconhecida.")

    def _token_da_pessoa(self):
        acesso = self.credencial.get("access_token")
        expira = self.credencial.get("expires_at")
        vencido = isinstance(expira, (int, float)) and expira - 60 <= time.time()
        if isinstance(acesso, str) and acesso and not vencido:
            return acesso
        return self._renovar()

    def _renovar(self):
        novos = _renovar(self.config, self.credencial, self.prazo, obrigatorio=True)["tokens_novos"]
        self.tokens_novos = novos
        return novos["access_token"]

    def renovar_depois_de_401(self):
        if self.modo == "oauth_user" and self.tokens_novos is None and self.credencial.get("refresh_token"):
            self.token = self._renovar()
            return True
        if self.modo == "client_credentials" and self.token is not None:
            self.token = None
            return True
        return False


def _pedir_token(auth, credencial, campos, prazo, config):
    endpoint = auth.get("token_endpoint")
    if not isinstance(endpoint, str) or urllib.parse.urlsplit(endpoint).scheme not in ("http", "https"):
        raise _Falha("auth_invalida", "Endereço de token não configurado.")
    corpo = dict(campos)
    if auth.get("client_id"):
        corpo["client_id"] = str(auth["client_id"])
    segredo = credencial.get("client_secret")
    if isinstance(segredo, str) and segredo:
        corpo["client_secret"] = segredo
    escopos = auth.get("scopes")
    if isinstance(escopos, list):
        escopos = " ".join(str(item) for item in escopos if item)
    if escopos and campos.get("grant_type") != "authorization_code":
        corpo["scope"] = str(escopos)
    if auth.get("resource"):
        corpo["resource"] = str(auth["resource"])
    pedido = urllib.request.Request(
        endpoint,
        data=urllib.parse.urlencode(corpo).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
    )
    try:
        with _abridor(config).open(pedido, timeout=_restante(prazo)) as resposta:
            dados = json.loads(_ler_limitado(resposta, 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as erro:
        try:
            dados = json.loads(_ler_limitado(erro, 64 * 1024).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            dados = {}
        codigo = str(dados.get("error") or "") if isinstance(dados, dict) else ""
        if codigo == "invalid_grant":
            raise _Falha("precisa_login", "O login venceu. Conecte a conta de novo.") from None
        raise _Falha("token_recusado", "O servidor de login recusou o pedido: " + codigo[:80]) from None
    except (socket.timeout, TimeoutError):
        raise _Falha("tempo_esgotado", "O servidor de login não respondeu no tempo limite.") from None
    except urllib.error.URLError:
        raise _Falha("sem_conexao", "Não consegui conectar ao servidor de login.") from None
    except (UnicodeDecodeError, ValueError):
        raise _Falha("resposta_invalida", "O servidor de login devolveu uma resposta inválida.") from None
    if not isinstance(dados, dict) or not isinstance(dados.get("access_token"), str):
        raise _Falha("resposta_invalida", "O servidor de login não devolveu um token.")
    return dados


def _tokens(dados, refresh_anterior=None):
    novos = {"access_token": dados["access_token"]}
    refresh = dados.get("refresh_token") or refresh_anterior
    if isinstance(refresh, str) and refresh:
        novos["refresh_token"] = refresh
    validade = dados.get("expires_in")
    if isinstance(validade, (int, float)) and validade > 0:
        novos["expires_at"] = int(time.time() + validade)
    if isinstance(dados.get("scope"), str):
        novos["scope"] = dados["scope"][:2000]
    return novos


def _renovar(config, credencial, prazo, obrigatorio):
    refresh = credencial.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        raise _Falha("precisa_login", "Conecte a conta para usar este servidor MCP.")
    auth = config.get("auth") if isinstance(config.get("auth"), dict) else {}
    dados = _pedir_token(auth, credencial, {"grant_type": "refresh_token", "refresh_token": refresh}, prazo, config)
    return {"ok": True, "tokens_novos": _tokens(dados, refresh)}


def _trocar_codigo(config, credencial, prazo):
    auth = config.get("auth") if isinstance(config.get("auth"), dict) else {}
    codigo = credencial.get("code")
    verificador = credencial.get("code_verifier")
    if not isinstance(codigo, str) or not isinstance(verificador, str):
        raise _Falha("auth_invalida", "Código de login ausente.")
    campos = {
        "grant_type": "authorization_code",
        "code": codigo,
        "redirect_uri": str(config.get("redirect_uri") or ""),
        "code_verifier": verificador,
    }
    dados = _pedir_token(auth, credencial, campos, prazo, config)
    return {"ok": True, "tokens_novos": _tokens(dados)}


# ============================================================
# DESCOBERTA OAUTH (RFC 9728 + RFC 8414)
# ============================================================


def _obter_json(url, prazo, config, metodo="GET", corpo=None, cabecalhos=None):
    pedido = urllib.request.Request(url, data=corpo, headers=dict(cabecalhos or {"Accept": "application/json"}), method=metodo)
    try:
        with _abridor(config).open(pedido, timeout=_restante(prazo)) as resposta:
            return json.loads(_ler_limitado(resposta, 1024 * 1024).decode("utf-8")), dict(resposta.headers)
    except urllib.error.HTTPError as erro:
        cabecalhos_erro = dict(erro.headers or {})
        erro.close()
        return None, {"_status": erro.code, **cabecalhos_erro}
    except (socket.timeout, TimeoutError):
        raise _Falha("tempo_esgotado", "O servidor não respondeu no tempo limite.") from None
    except urllib.error.URLError:
        raise _Falha("sem_conexao", "Não consegui conectar ao servidor.") from None
    except (UnicodeDecodeError, ValueError):
        return None, {}


def _bem_conhecido(url, sufixo):
    partes = urllib.parse.urlsplit(url)
    caminho = partes.path.rstrip("/")
    base = partes.scheme + "://" + partes.netloc
    candidatos = []
    if caminho:
        candidatos.append(base + "/.well-known/" + sufixo + caminho)
    candidatos.append(base + "/.well-known/" + sufixo)
    return candidatos


def _metadados_do_recurso(url, prazo, config):
    corpo = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": VERSAO_INICIAL, "capabilities": {}, "clientInfo": CLIENTE}}
    ).encode("utf-8")
    _, cabecalhos = _obter_json(
        url, prazo, config, "POST", corpo,
        {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    candidatos = []
    desafio = ""
    for chave, valor in cabecalhos.items():
        if str(chave).lower() == "www-authenticate":
            desafio = str(valor)
    marca = 'resource_metadata="'
    if marca in desafio:
        candidatos.append(desafio.split(marca, 1)[1].split('"', 1)[0])
    candidatos.extend(_bem_conhecido(url, "oauth-protected-resource"))
    for candidato in candidatos:
        dados, _ = _obter_json(candidato, prazo, config)
        if isinstance(dados, dict) and dados.get("authorization_servers"):
            return dados
    return {}


def _descobrir(config, prazo):
    url = config.get("url")
    if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise _Falha("url_invalida", "Endereço do servidor MCP inválido.")
    recurso = _metadados_do_recurso(url, prazo, config)
    servidores = recurso.get("authorization_servers") or []
    emissor = servidores[0] if servidores and isinstance(servidores[0], str) else None
    if emissor is None:
        partes = urllib.parse.urlsplit(url)
        emissor = partes.scheme + "://" + partes.netloc
    metadados = {}
    for candidato in _bem_conhecido(emissor, "oauth-authorization-server") + _bem_conhecido(emissor, "openid-configuration"):
        dados, _ = _obter_json(candidato, prazo, config)
        if isinstance(dados, dict) and dados.get("authorization_endpoint") and dados.get("token_endpoint"):
            metadados = dados
            break
    if not metadados:
        raise _Falha("descoberta_falhou", "Não encontrei os endereços de login deste servidor. Preencha à mão.")
    escopos = recurso.get("scopes_supported") or metadados.get("scopes_supported") or []
    return {
        "ok": True,
        "authorization_endpoint": str(metadados["authorization_endpoint"])[:2000],
        "token_endpoint": str(metadados["token_endpoint"])[:2000],
        "registration_endpoint": str(metadados.get("registration_endpoint") or "")[:2000],
        "scopes_supported": [str(item)[:200] for item in escopos if isinstance(item, str)][:100],
        "resource": str(recurso.get("resource") or "")[:2000],
        "pkce_s256": "S256" in (metadados.get("code_challenge_methods_supported") or []),
    }
