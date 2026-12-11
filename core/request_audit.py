"""
Registro genérico de auditoria das ações feitas por usuários via HTTP.

Toda requisição de alteração (POST, PUT, PATCH, DELETE) feita por um
usuário autenticado gera um evento na página "Logs do sistema" com quem
pediu, o que pediu, sobre qual recurso e como a API respondeu. Quando o
domínio já registrou um evento de auditoria próprio para a requisição, o
genérico é omitido para não duplicar a linha.

O status descreve a resposta da API, nunca o resultado final de uma
operação assíncrona: uma execução "aceita" ainda não rodou.

Corpo da requisição, corpo da resposta e query string nunca são
registrados.
"""

from __future__ import annotations

from urllib.parse import parse_qs
import json
import logging
import re

from core.event_logger import log_event
from core.request_context import RequestAudit


MUTATION_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Respostas JSON maiores que isto não são inspecionadas em busca de
# ``status: error``; o status HTTP continua valendo.
MAX_SNIFF_BYTES = 64 * 1024

_METHOD_VERBS = {
    "POST": "Solicitação",
    "PUT": "Alteração",
    "PATCH": "Alteração",
    "DELETE": "Remoção",
}

_ID_PARAM = re.compile(r"(^|_)id$")


class JsonErrorSniffer:
    """Detecta ``{"status": "error"}`` em respostas JSON pequenas."""

    def __init__(self) -> None:
        self.enabled = False
        self.buffer = bytearray()
        self.overflow = False

    def start(self, headers) -> None:
        content_type = ""
        encoded = False
        for key, value in headers:
            name = key.decode("latin-1").lower()
            if name == "content-type":
                content_type = value.decode("latin-1").lower()
            elif name == "content-encoding":
                encoded = True
        self.enabled = content_type.startswith("application/json") and not encoded

    def feed(self, chunk: bytes) -> None:
        if not self.enabled or self.overflow:
            return
        if len(self.buffer) + len(chunk) > MAX_SNIFF_BYTES:
            self.overflow = True
            self.buffer.clear()
            return
        self.buffer.extend(chunk)

    def reported_error(self) -> bool:
        if not self.enabled or self.overflow or not self.buffer:
            return False
        try:
            payload = json.loads(self.buffer.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return False
        return isinstance(payload, dict) and payload.get("status") == "error"


def _result_status(http_status: int, json_error: bool) -> tuple[str, int]:
    if http_status >= 500:
        return "failed", logging.ERROR
    if http_status in (401, 403):
        return "denied", logging.WARNING
    if http_status >= 400 or json_error:
        return "rejected", logging.WARNING
    return "accepted", logging.INFO


_RESULT_TEXT = {
    "accepted": "aceita",
    "denied": "negada por falta de permissão",
    "rejected": "recusada",
    "failed": "falhou no servidor",
}


def _humanize(name: str) -> str:
    return name.replace("_", " ").strip().capitalize()


# Nome legível de cada tipo de recurso na mensagem do log.
_RESOURCE_LABELS = {
    "agent": "Device",
    "execution": "execução",
    "project": "projeto",
    "robot": "robô",
    "version": "versão",
    "schedule": "agendamento",
    "user": "usuário",
    "role": "perfil",
    "credential": "credencial",
    "folder": "pasta",
    "library": "biblioteca",
    "template": "template",
    "comment": "comentário",
    "attachment": "anexo",
}

# Únicos parâmetros de query aceitos na auditoria: identificadores
# numéricos. Qualquer outro parâmetro (tokens, filtros) nunca é lido.
_QUERY_ID_PARAMS = ("execution_id",)


def _safe_identifier(value) -> str | None:
    text = " ".join(str(value).split())[:64]
    return text or None


def _query_identifiers(scope) -> list[tuple[str, str]]:
    raw = scope.get("query_string") or b""
    if not raw:
        return []
    try:
        params = parse_qs(raw.decode("latin-1"), keep_blank_values=False)
    except Exception:
        return []
    found = []
    for key in _QUERY_ID_PARAMS:
        values = params.get(key) or []
        if values and values[0].isdigit() and len(values[0]) <= 12:
            found.append((key[:-3], values[0]))
    return found


def _route_identity(scope) -> tuple[str, str, str | None, str | None, list[tuple[str, str]]]:
    """
    Retorna (descrição, componente, tipo do recurso, id do recurso,
    identificadores em ordem para exibir na mensagem).
    """

    route = scope.get("route")
    path_format = getattr(route, "path_format", None) or scope.get("path") or ""
    summary = getattr(route, "summary", None)
    endpoint = getattr(route, "endpoint", None)
    description = summary or (_humanize(endpoint.__name__) if endpoint else path_format)

    segments = [segment for segment in path_format.strip("/").split("/") if segment]
    component = segments[0] if segments else "api"

    identifiers: list[tuple[str, str]] = []
    path_params = scope.get("path_params") or {}
    for key, value in path_params.items():
        if _ID_PARAM.search(key):
            identifier = _safe_identifier(value)
            if identifier:
                identifiers.append((key[:-3] if key.endswith("_id") else component, identifier))
    identifiers.extend(_query_identifiers(scope))

    resource_type = component
    resource_id = None
    if identifiers:
        # O último identificador é o recurso mais específico; um
        # execution_id da query identifica a execução afetada.
        resource_type, resource_id = identifiers[-1]

    return description, component, resource_type, resource_id, identifiers


def _identifiers_text(identifiers: list[tuple[str, str]]) -> str:
    if not identifiers:
        return ""
    parts = []
    for resource_type, identifier in identifiers:
        label = _RESOURCE_LABELS.get(resource_type, resource_type.replace("_", " "))
        parts.append(f"{label} #{identifier}" if identifier.isdigit() else f"{label} {identifier}")
    return f" ({', '.join(parts)})"


def emit_request_audit(
    scope,
    audit: RequestAudit,
    http_status: int,
    sniffer: JsonErrorSniffer,
) -> None:
    method = scope.get("method", "")
    if method not in MUTATION_METHODS:
        return
    if audit.user_id is None or audit.domain_event_emitted:
        return

    status, level = _result_status(http_status, sniffer.reported_error())
    description, component, resource_type, resource_id, identifiers = _route_identity(scope)
    verb = _METHOD_VERBS.get(method, "Solicitação")

    log_event(
        f"{verb} {_RESULT_TEXT[status]}: {description}{_identifiers_text(identifiers)}",
        event=f"http.action.{status}",
        category="AUDIT",
        component=component,
        status=status,
        actor_user_id=audit.user_id,
        actor_username=audit.username,
        action=description,
        resource_type=resource_type,
        resource_id=resource_id,
        ui_visible=True,
        level=level,
        http_method=method,
        endpoint=getattr(scope.get("route"), "path_format", None) or scope.get("path"),
        http_status=http_status,
    )
