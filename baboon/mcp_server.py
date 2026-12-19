"""Endpoint /mcp do SAVANNAZ Baboon.

Fluxo de um pedido:

    1. Porta de entrada (McpEndpoint.__call__), ainda no contexto
       HTTP do Lion:
         - recusa Origin de navegador que não esteja na lista do Lion;
         - exige "Authorization: Bearer svz_mcp_...". Cookies de
           sessão e tokens da API não servem aqui;
         - recusa quando o MCP está desligado;
         - guarda request_id e IP no scope, porque o SDK atende o
           pedido em outra tarefa, onde as ContextVars não chegam.
    2. SDK MCP (modo sem sessão, resposta JSON) decodifica o JSON-RPC.
    3. Handlers (_listar_ferramentas e _chamar_ferramenta) validam o
       token de novo, conferem escopo, Role, RBAC e limite por minuto,
       executam e gravam a auditoria. O trabalho com banco roda numa
       thread, para não travar o loop do servidor.

Mensagens devolvidas ao cliente são sempre textos controlados.
Exceções e tracebacks ficam só no log do sistema, com o request_id.
"""

from __future__ import annotations

import contextlib
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import anyio
import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from auth.origin_security import obter_origins_permitidos
from baboon import service
from baboon.mcp_diagnostic_tools import MCP_DIAGNOSTIC_TOOLS
from baboon.mcp_execute_tools import MCP_EXECUTE_TOOLS
from baboon.mcp_read_tools import MCP_READ_TOOLS, McpToolInputError
from baboon.mcp_tools import obter_ferramenta
from core.request_context import (
    client_ip_context,
    get_client_ip,
    get_request_id,
    request_id_context,
)

logger = logging.getLogger(__name__)

SERVER_NAME = "savannaz-mcp"

# Chaves no scope ASGI usadas para levar o contexto da requisição
# até os handlers do SDK.
_STATE_REQUEST_ID = "baboon_request_id"
_STATE_CLIENT_IP = "baboon_client_ip"

_BEARER = "bearer "

# Ferramentas que o /mcp atende. Uma ferramenta do catálogo sem
# implementação aqui não aparece nem pode ser chamada.
MCP_TOOLS = {**MCP_READ_TOOLS, **MCP_DIAGNOSTIC_TOOLS, **MCP_EXECUTE_TOOLS}

# Intervalo mínimo entre dois avisos no log sobre o mesmo IP que
# passou do teto de recusas gravadas na auditoria.
_AVISO_TETO_SEGUNDOS = 60


def _token_do_cabecalho(valor: str | None) -> str | None:
    if not valor or not valor[: len(_BEARER)].lower() == _BEARER:
        return None
    token = valor[len(_BEARER):].strip()
    return token or None


def _prefixo(token: str | None) -> str | None:
    """Prefixo de exibição, só para tokens no formato do MCP."""
    if not token or not token.startswith(service.MCP_TOKEN_PREFIX):
        return None
    return token[: service.MCP_TOKEN_DISPLAY_LENGTH]


def _resultado_erro(mensagem: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=mensagem)],
        is_error=True,
    )


def _descrever_validacao(erro: ValidationError) -> str:
    """Resume o erro de entrada sem repetir os valores enviados."""
    campos = []
    for item in erro.errors()[:5]:
        local = ".".join(str(parte) for parte in item.get("loc", ())) or "entrada"
        campos.append(f"{local} ({item.get('type', 'inválido')})")
    return "Entrada inválida: " + ", ".join(campos) + "."


def montar_endpoint_mcp(app, endpoint: "McpEndpoint") -> None:
    """
    Registra o endpoint em /mcp e /mcp/, com início e fim no ciclo
    de vida do app.

    A rota exata /mcp é necessária: sem ela, um pedido sem barra
    final cairia no fallback do frontend empacotado em vez de ser
    redirecionado para o mount.
    """
    app.add_route("/mcp", endpoint, include_in_schema=False)
    app.mount("/mcp", endpoint)
    app.router.on_startup.append(endpoint.iniciar)
    app.router.on_shutdown.append(endpoint.encerrar)


class McpEndpoint:
    """
    Aplicação ASGI montada em /mcp.

    O gerenciador do SDK precisa de uma tarefa de fundo ativa:
    iniciar() no startup do Lion e encerrar() no shutdown.
    """

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        origins_permitidos: Callable[[], list[str]] = obter_origins_permitidos,
    ) -> None:
        self._session_factory = session_factory
        self._origins_permitidos = origins_permitidos
        self._server = Server(
            SERVER_NAME,
            on_list_tools=self._listar_ferramentas,
            on_call_tool=self._chamar_ferramenta,
        )
        self._manager: StreamableHTTPSessionManager | None = None
        self._stack: contextlib.AsyncExitStack | None = None
        # Só controla a frequência do aviso no log. O teto em si é
        # contado no banco, pela auditoria.
        self._avisos_teto: dict[str | None, float] = {}

    # --------------------------------------------------------
    # Ciclo de vida
    # --------------------------------------------------------

    async def iniciar(self) -> None:
        if self._manager is not None:
            return
        # A proteção de DNS rebinding do SDK aceita só localhost.
        # O Lion atende a rede interna, então a conferência de Origin
        # é feita aqui, com a mesma lista do restante do Lion.
        manager = StreamableHTTPSessionManager(
            app=self._server,
            stateless=True,
            json_response=True,
            security_settings=TransportSecuritySettings(
                enable_dns_rebinding_protection=False,
            ),
        )
        stack = contextlib.AsyncExitStack()
        await stack.enter_async_context(manager.run())
        self._manager = manager
        self._stack = stack

    async def encerrar(self) -> None:
        stack, self._stack, self._manager = self._stack, None, None
        if stack is not None:
            await stack.aclose()

    # --------------------------------------------------------
    # Porta de entrada HTTP
    # --------------------------------------------------------

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            return

        if self._manager is None:
            await self._responder(send, 503, "O MCP ainda não está pronto.")
            return

        cabecalhos = {
            chave.decode("latin-1").lower(): valor.decode("latin-1")
            for chave, valor in scope.get("headers", [])
        }

        origin = cabecalhos.get("origin")
        if origin and origin not in self._origins_permitidos():
            # Pedido vindo de uma página no navegador que não é o Lion.
            await anyio.to_thread.run_sync(
                self._auditar_recusa_entrada,
                None,
                "Origem não permitida.",
                get_request_id(),
                get_client_ip(),
            )
            await self._responder(send, 403, "Origem não permitida.")
            return

        token = _token_do_cabecalho(cabecalhos.get("authorization"))
        if not token:
            await self._responder(send, 401, "Token MCP ausente.", autenticar=True)
            return

        recusa = await anyio.to_thread.run_sync(
            self._conferir_entrada,
            token,
            get_request_id(),
            get_client_ip(),
        )
        if recusa:
            status, mensagem = recusa
            await self._responder(send, status, mensagem, autenticar=status == 401)
            return

        state = scope.setdefault("state", {})
        state[_STATE_REQUEST_ID] = get_request_id()
        state[_STATE_CLIENT_IP] = get_client_ip()

        await self._manager.handle_request(scope, receive, send)

    @staticmethod
    async def _responder(send, status: int, mensagem: str, *, autenticar: bool = False) -> None:
        corpo = json.dumps({"detail": mensagem}, ensure_ascii=False).encode("utf-8")
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(corpo)).encode("ascii")),
            (b"cache-control", b"no-store"),
        ]
        if autenticar:
            headers.append((b"www-authenticate", b'Bearer realm="savannaz-mcp"'))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": corpo})

    def _conferir_entrada(
        self,
        token: str,
        request_id: str | None,
        client_ip: str | None,
    ) -> tuple[int, str] | None:
        """Valida token e interruptor geral. Devolve (status, mensagem) se recusar."""
        with self._contexto(request_id, client_ip), self._sessao() as db:
            try:
                registro, usuario = service.validar_token_mcp(db, token)
            except service.McpAccessDenied as erro:
                self._auditar_recusa(db, erro.message, client_ip, token_prefix=_prefixo(token))
                return 401, erro.message

            if not service.obter_configuracao_geral(db).enabled:
                mensagem = "O MCP está desligado neste Lion."
                self._auditar_recusa(db, mensagem, client_ip,
                                     actor=usuario, token_prefix=registro.token_prefix)
                return 403, mensagem
        return None

    def _auditar_recusa_entrada(
        self,
        token: str | None,
        mensagem: str,
        request_id: str | None,
        client_ip: str | None,
    ) -> None:
        with self._contexto(request_id, client_ip), self._sessao() as db:
            self._auditar_recusa(db, mensagem, client_ip, token_prefix=_prefixo(token))

    def _auditar_recusa(self, db: Session, mensagem: str, client_ip: str | None, **campos) -> None:
        """
        Grava a recusa na porta de entrada, até o teto por IP e por
        minuto. Acima do teto a recusa continua, só não vira linha na
        auditoria; o log recebe no máximo um aviso por minuto por IP.
        """
        try:
            liberado = service.pode_auditar_recusa_entrada(db, client_ip=client_ip)
        except Exception:
            db.rollback()
            logger.exception("Falha ao conferir o teto de recusas do MCP.")
            liberado = True

        if liberado:
            self._auditar(db, service.MCP_EVENT_ACCESS_DENIED, "denied", mensagem, **campos)
            return

        agora = time.monotonic()
        ultimo = self._avisos_teto.get(client_ip)
        if ultimo is None or agora - ultimo >= _AVISO_TETO_SEGUNDOS:
            if len(self._avisos_teto) > 1000:
                self._avisos_teto.clear()
            self._avisos_teto[client_ip] = agora
            logger.warning(
                "MCP: muitas recusas do mesmo IP; as próximas deste minuto não serão gravadas na auditoria."
            )

    # --------------------------------------------------------
    # Handlers do SDK
    # --------------------------------------------------------

    async def _listar_ferramentas(self, ctx, params) -> types.ListToolsResult:
        token, request_id, client_ip = self._dados_do_pedido(ctx)
        resultado = await anyio.to_thread.run_sync(
            self._listar_sync, token, request_id, client_ip
        )
        if isinstance(resultado, str):
            raise MCPError(code=types.INVALID_REQUEST, message=resultado)
        return types.ListToolsResult(tools=resultado)

    def _listar_sync(
        self,
        token: str | None,
        request_id: str | None,
        client_ip: str | None,
    ) -> list[types.Tool] | str:
        with self._contexto(request_id, client_ip), self._sessao() as db:
            try:
                registro, usuario = service.validar_token_mcp(db, token)
                nomes = service.listar_ferramentas_disponiveis(db, token=registro, usuario=usuario)
            except service.McpAccessDenied as erro:
                return erro.message
            except Exception:
                logger.exception("Falha ao listar ferramentas MCP (request_id=%s).", request_id)
                return "Falha ao listar as ferramentas."

        ferramentas = []
        for nome in nomes:
            implementada = MCP_TOOLS.get(nome)
            definicao = obter_ferramenta(nome)
            if not implementada or not definicao:
                continue
            ferramentas.append(
                types.Tool(
                    name=nome,
                    title=definicao.title,
                    description=definicao.description,
                    input_schema=implementada.entrada.model_json_schema(),
                    annotations=types.ToolAnnotations(
                        read_only_hint=implementada.somente_leitura,
                        destructive_hint=implementada.destrutiva,
                        idempotent_hint=implementada.idempotente,
                        open_world_hint=implementada.mundo_aberto,
                    ),
                )
            )
        return ferramentas

    async def _chamar_ferramenta(self, ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        token, request_id, client_ip = self._dados_do_pedido(ctx)
        return await anyio.to_thread.run_sync(
            self._chamar_sync,
            token,
            params.name,
            dict(params.arguments or {}),
            request_id,
            client_ip,
        )

    def _chamar_sync(
        self,
        token: str | None,
        nome: str,
        argumentos: dict[str, Any],
        request_id: str | None,
        client_ip: str | None,
    ) -> types.CallToolResult:
        evento = service.MCP_EVENT_TOOL_CALL
        nome_auditado = nome[:64] if isinstance(nome, str) else None

        with self._contexto(request_id, client_ip), self._sessao() as db:
            try:
                registro, usuario = service.validar_token_mcp(db, token)
            except service.McpAccessDenied as erro:
                self._auditar(db, evento, "denied", erro.message,
                              token_prefix=_prefixo(token), tool_name=nome_auditado)
                return _resultado_erro(erro.message)

            auditoria = {
                "actor": usuario,
                "token_prefix": registro.token_prefix,
                "tool_name": nome_auditado,
            }

            try:
                ferramenta = MCP_TOOLS.get(nome)
                if ferramenta is None:
                    raise service.McpAccessDenied("Ferramenta indisponível.")
                service.autorizar_ferramenta(db, token=registro, usuario=usuario, tool_name=nome)
                service.verificar_limite_chamadas(db, usuario=usuario)
                service.verificar_limite_execucoes(db, usuario=usuario, tool_name=nome)
            except service.McpAccessDenied as erro:
                self._auditar(db, evento, "denied", erro.message, **auditoria)
                return _resultado_erro(erro.message)

            try:
                entrada = ferramenta.entrada.model_validate(argumentos)
                saida = ferramenta.executar(db, usuario, entrada)
                texto = saida.model_dump_json()
            except ValidationError as erro:
                db.rollback()
                mensagem = _descrever_validacao(erro)
                self._auditar(db, evento, "error", mensagem, **auditoria)
                return _resultado_erro(mensagem)
            except McpToolInputError as erro:
                db.rollback()
                self._auditar(db, evento, "error", erro.message, **auditoria)
                return _resultado_erro(erro.message)
            except Exception:
                db.rollback()
                logger.exception(
                    "Falha na ferramenta MCP %s (request_id=%s).", nome_auditado, request_id
                )
                mensagem = "Falha ao executar a ferramenta. Consulte o log do Lion."
                self._auditar(db, evento, "error", mensagem, **auditoria)
                return _resultado_erro(mensagem)

            service.registrar_uso_token(registro)
            self._auditar(db, evento, "allowed", f"Ferramenta MCP {nome_auditado} usada.", **auditoria)

        return types.CallToolResult(
            content=[types.TextContent(type="text", text=texto)],
            is_error=False,
        )

    # --------------------------------------------------------
    # Apoio
    # --------------------------------------------------------

    @staticmethod
    def _dados_do_pedido(ctx) -> tuple[str | None, str | None, str | None]:
        request = getattr(ctx, "request", None)
        if request is None:
            return None, None, None
        state = request.scope.get("state") or {}
        return (
            _token_do_cabecalho(request.headers.get("authorization")),
            state.get(_STATE_REQUEST_ID),
            state.get(_STATE_CLIENT_IP),
        )

    @contextlib.contextmanager
    def _sessao(self):
        db = self._session_factory()
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    @contextlib.contextmanager
    def _contexto(request_id: str | None, client_ip: str | None):
        """Reaplica request_id e IP na thread, para log e auditoria."""
        token_id = request_id_context.set(request_id)
        token_ip = client_ip_context.set(client_ip)
        try:
            yield
        finally:
            request_id_context.reset(token_id)
            client_ip_context.reset(token_ip)

    @staticmethod
    def _auditar(db: Session, event: str, outcome: str, message: str, **campos) -> None:
        """Grava a auditoria e confirma. Uma falha aqui não vaza ao cliente."""
        try:
            service.registrar_auditoria_mcp(
                db,
                event=event,
                outcome=outcome,
                message=message,
                reason=message if outcome != "allowed" else None,
                **campos,
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Falha ao gravar a auditoria do MCP.")
