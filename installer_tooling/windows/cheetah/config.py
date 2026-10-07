from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlparse


_RUNTIME = "3.12.3"


@dataclass(frozen=True, slots=True)
class CheetahInstallerConfig:
    control_room_url: str
    enrollment_token: str
    runner_name: str
    tags: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ("desktop", "python")
    runtime_version: str = _RUNTIME
    agent_id: str = ""
    port: int = 8000
    rpa_directory: str = r"C:\ProgramData\Savannaz\Cheetah\robots"
    execution_username: str | None = None
    execution_domain: str | None = None

    def __post_init__(self) -> None:
        parsed = urlparse(self.control_room_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("URL do Control Room inválida.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("A URL do Control Room não pode conter credenciais, query ou fragmento.")
        if parsed.scheme == "http" and not _is_trusted_private_endpoint(parsed.hostname):
            raise ValueError("Use HTTPS para um Control Room que não esteja em uma rede privada.")
        if len(self.enrollment_token.strip()) < 16:
            raise ValueError("Token de inscrição inválido.")
        name = self.runner_name.strip()
        if not name or len(name) > 96 or re.search(r"[\x00-\x1f]", name):
            raise ValueError("Nome do Runner inválido.")
        if not 1024 <= self.port <= 65535:
            raise ValueError("Porta do Runner deve estar entre 1024 e 65535.")
        if self.agent_id and (len(self.agent_id) > 128 or re.search(r"[\x00-\x1f]", self.agent_id)):
            raise ValueError("O identificador do Runner é inválido.")
        if self.runtime_version != _RUNTIME:
            raise ValueError(f"Runtime não suportado; utilize Python {_RUNTIME}.")

    def __repr__(self) -> str:
        return (
            "CheetahInstallerConfig("
            f"control_room_url={self.control_room_url!r}, enrollment_token='<redacted>', "
            f"runner_name={self.runner_name!r}, runtime_version={self.runtime_version!r})"
        )

    def to_payload(self) -> dict[str, object]:
        return {
            "schema_version": 2,
            "product": "SAVANNAZ Cheetah",
            "control_room_url": self.control_room_url.rstrip("/"),
            "agent_token": self.enrollment_token,
            "runner_name": self.runner_name.strip(),
            "agent_id": self.agent_id or self.runner_name.strip(),
            "port": self.port,
            "rpa_directory": self.rpa_directory,
            "execution_username": self.execution_username,
            "execution_domain": self.execution_domain,
            "tags": list(self.tags),
            "capabilities": list(self.capabilities),
            "runtime_version": self.runtime_version,
            "python_mode": "embedded",
            "python_executable": r"C:\Program Files\Savannaz\Cheetah\runtime\python\python.exe",
        }

    def to_installer_defaults(self) -> dict[str, object]:
        """Return only non-secret values that may enter the compiler workspace."""
        defaults = self.to_payload()
        defaults.pop("agent_token")
        return defaults


def _is_trusted_private_endpoint(hostname: str) -> bool:
    if hostname.casefold() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(hostname)
        return address.is_loopback or address.is_private
    except ValueError:
        # Nomes DNS sem ponto representam descoberta de serviço na LAN/cluster.
        return "." not in hostname
