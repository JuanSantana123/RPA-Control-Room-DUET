from contextvars import ContextVar
import re
import uuid


REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
request_id_context: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)


def normalize_request_id(candidate: str | None) -> str:
    if candidate and REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return str(uuid.uuid4())


def get_request_id() -> str | None:
    return request_id_context.get()


# Endereço da conexão TCP que originou a requisição. Cabeçalhos como
# X-Forwarded-For não são considerados: o cliente pode forjá-los.
client_ip_context: ContextVar[str | None] = ContextVar(
    "client_ip",
    default=None,
)


def get_client_ip() -> str | None:
    return client_ip_context.get()


class RequestAudit:
    """
    Estado de auditoria compartilhado ao longo de uma requisição HTTP.

    O middleware cria a instância e a publica na ContextVar. Dependências
    síncronas do FastAPI rodam numa cópia do contexto, então elas nunca
    chamam ``set``: apenas preenchem os atributos deste objeto, que é o
    mesmo visto pelo middleware.
    """

    __slots__ = ("user_id", "username", "domain_event_emitted")

    def __init__(self) -> None:
        self.user_id: int | None = None
        self.username: str | None = None
        self.domain_event_emitted = False


request_audit_context: ContextVar[RequestAudit | None] = ContextVar(
    "request_audit",
    default=None,
)


def register_request_actor(user) -> None:
    """Associa o usuário autenticado à requisição em andamento."""

    audit = request_audit_context.get()
    if audit is None or user is None:
        return
    audit.user_id = getattr(user, "id", None)
    audit.username = getattr(user, "username", None)


def mark_domain_audit_event() -> None:
    """Indica que a requisição já gerou um evento de auditoria específico."""

    audit = request_audit_context.get()
    if audit is not None:
        audit.domain_event_emitted = True
