from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from core.legacy_compat import LEGACY_PROTOCOL_SCHEME
from core.tls_pinning import TlsPinningError, normalizar_fingerprint


PROTOCOL_SCHEME = "savannaz"


@dataclass(frozen=True)
class OpenProjectRequest:
    server: str
    project_id: int
    project_name: str
    launch_code: str
    # Impressão digital do certificado HTTPS do Lion; None em HTTP ou em
    # Control Rooms anteriores ao HTTPS automático.
    tls_sha256: str | None = None


def parse_open_project_uri(uri: str) -> OpenProjectRequest:
    """Interpreta savannaz://open?server=...&project_id=...&project_name=...&code=..."""

    parsed = urlparse(uri)

    if parsed.scheme.lower() not in {PROTOCOL_SCHEME, LEGACY_PROTOCOL_SCHEME}:
        raise ValueError("Protocolo inválido.")

    if parsed.netloc.lower() != "open":
        raise ValueError("Ação do protocolo SAVANNAZ não suportada.")

    params = parse_qs(parsed.query)

    def required(name: str) -> str:
        values = params.get(name)

        if not values or not values[0]:
            raise ValueError(f"Parâmetro obrigatório ausente: {name}")

        return values[0]

    server = required("server").rstrip("/")
    project_id = int(required("project_id"))
    project_name = required("project_name")
    launch_code = required("code")

    if not server.lower().startswith(("http://", "https://")):
        raise ValueError("URL do Control Room inválida.")

    tls_sha256: str | None = None
    tls_values = params.get("tls_sha256")
    if tls_values and tls_values[0]:
        if not server.lower().startswith("https://"):
            raise ValueError("Certificado informado para um Control Room sem HTTPS.")
        try:
            tls_sha256 = normalizar_fingerprint(tls_values[0])
        except TlsPinningError as error:
            raise ValueError("Impressão digital do certificado inválida.") from error

    return OpenProjectRequest(
        server=server,
        project_id=project_id,
        project_name=project_name,
        launch_code=launch_code,
        tls_sha256=tls_sha256,
    )
