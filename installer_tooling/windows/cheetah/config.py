from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlparse


_RUNTIME = "3.12.3"


@dataclass(frozen=True, slots=True)
class CheetahInstallerConfig:
    control_room_url: str
    enrollment_grant: str
    runner_name: str
    tags: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ("desktop", "python")
    runtime_version: str = _RUNTIME
    agent_id: str = ""
    port: int = 8000
    rpa_directory: str = r"C:\ProgramData\Savannaz\Cheetah\robots"
    execution_username: str | None = None
    execution_domain: str | None = None
    # Impressão digital SHA-256 do certificado HTTPS do Lion. Obrigatória para
    # https://; o instalador só entrega o vínculo a este certificado.
    control_room_tls_sha256: str = ""

    def __post_init__(self) -> None:
        parsed = urlparse(self.control_room_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("URL do Control Room inválida.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("A URL do Control Room não pode conter credenciais, query ou fragmento.")
        if parsed.path not in {"", "/"} or not _is_valid_endpoint_host(parsed.hostname):
            raise ValueError("A URL do Control Room deve apontar para uma origem válida.")
        if parsed.scheme == "http" and not is_trusted_private_endpoint(parsed.hostname):
            raise ValueError("Use HTTPS para um Control Room que não esteja em uma rede privada.")
        fingerprint = re.sub(r"[\s:]", "", self.control_room_tls_sha256 or "").lower()
        if fingerprint and not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError("Impressão digital do certificado do Control Room inválida.")
        if parsed.scheme == "https" and not fingerprint:
            raise ValueError("O certificado HTTPS do Control Room não está configurado.")
        object.__setattr__(self, "control_room_tls_sha256", fingerprint)
        if len(self.enrollment_grant.strip()) < 32:
            raise ValueError("Convite de instalação inválido.")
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
            f"control_room_url={self.control_room_url!r}, enrollment_grant='<redacted>', "
            f"runner_name={self.runner_name!r}, runtime_version={self.runtime_version!r})"
        )

    def to_installer_defaults(self) -> dict[str, object]:
        """Valores não secretos usados somente pelo fallback legado."""
        return {
            "schema_version": 2,
            "product": "SAVANNAZ Cheetah",
            "control_room_url": self.control_room_url.rstrip("/"),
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

    def to_installer_descriptor(self) -> dict[str, str]:
        """Descritor personalizado mínimo; jamais contém o token permanente."""
        descriptor = {
            "control_room_url": self.control_room_url.rstrip("/"),
            "agent_id": self.agent_id or self.runner_name.strip(),
            "runner_name": self.runner_name.strip(),
            "enrollment_grant": self.enrollment_grant.strip(),
        }
        if self.control_room_tls_sha256:
            descriptor["control_room_tls_sha256"] = self.control_room_tls_sha256
        return descriptor


def is_trusted_private_endpoint(hostname: str) -> bool:
    normalized = hostname.strip()
    if normalized.casefold() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(normalized)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if address.is_loopback or address.is_link_local:
            return True
        if isinstance(address, ipaddress.IPv4Address):
            return any(address in network for network in (
                ipaddress.ip_network("10.0.0.0/8"),
                ipaddress.ip_network("172.16.0.0/12"),
                ipaddress.ip_network("192.168.0.0/16"),
            ))
        return address in ipaddress.ip_network("fc00::/7")
    except ValueError:
        return "." not in normalized and _is_valid_dns_label(normalized)


def _is_valid_endpoint_host(hostname: str) -> bool:
    normalized = hostname.strip()
    if not normalized or normalized.endswith("."):
        return False
    try:
        ipaddress.ip_address(normalized)
        return True
    except ValueError:
        return all(_is_valid_dns_label(label) for label in normalized.split("."))


def _is_valid_dns_label(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", value))
