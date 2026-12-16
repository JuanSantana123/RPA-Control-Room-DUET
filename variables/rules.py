"""Regras de nome, valor e comentário das variáveis globais.

O Robot lê as variáveis pelo nome no próprio código (``os.getenv("x")``).
Esses nomes viram variáveis de ambiente do processo do Robot, por isso não podem colidir
com variáveis internas do SAVANNAZ nem com as do sistema que o Python e o
Windows precisam para iniciar o processo.
"""

from __future__ import annotations

import re

from core.legacy_compat import LEGACY_ENV_PREFIX

NAME_MAX_LENGTH = 64
VALUE_MAX_LENGTH = 4000
COMMENT_MAX_LENGTH = 500

_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
RESERVED_PREFIXES = ("rpa_", "savannaz_", LEGACY_ENV_PREFIX.lower())
RESERVED_NAMES = frozenset(
    name.lower()
    for name in (
        "PATH",
        "PATHEXT",
        "PYTHONPATH",
        "PYTHONHOME",
        "PYTHONSTARTUP",
        "COMSPEC",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "HOMEDRIVE",
        "HOMEPATH",
        "SYSTEMDRIVE",
        "USERNAME",
        "USERDOMAIN",
        "COMPUTERNAME",
        # Certificados confiáveis: trocar estes faria o Robot aceitar
        # conexões HTTPS interceptadas sem nenhum aviso.
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
    )
)
# Qualquer PYTHON* muda como o interpretador do Robot inicia.
SYSTEM_PREFIXES = ("python",)


class VariableRuleError(ValueError):
    """Regra violada; a mensagem já está pronta para o usuário (PT-BR)."""


def normalize_name(name: str) -> str:
    return name.lower()


def validate_name(name: str) -> str:
    if not isinstance(name, str):
        raise VariableRuleError("Informe o nome da variável.")
    cleaned = name.strip()
    if not cleaned:
        raise VariableRuleError("Informe o nome da variável.")
    if not _NAME_PATTERN.fullmatch(cleaned):
        raise VariableRuleError(
            f"Nome inválido: `{cleaned}`. Use até {NAME_MAX_LENGTH} caracteres, "
            "começando por letra, só com letras sem acento, números e _."
        )
    normalized = normalize_name(cleaned)
    if normalized.startswith(RESERVED_PREFIXES):
        raise VariableRuleError(
            f"O nome `{cleaned}` é reservado: não use os prefixos RPA_, SAVANNAZ_ ou {LEGACY_ENV_PREFIX}."
        )
    if normalized in RESERVED_NAMES or normalized.startswith(SYSTEM_PREFIXES):
        raise VariableRuleError(
            f"O nome `{cleaned}` é uma variável do sistema e não pode ser usado."
        )
    return cleaned


def validate_value(value: str) -> str:
    if not isinstance(value, str) or value == "":
        raise VariableRuleError("Informe o valor da variável.")
    if len(value) > VALUE_MAX_LENGTH:
        raise VariableRuleError(
            f"O valor pode ter no máximo {VALUE_MAX_LENGTH} caracteres."
        )
    if "\x00" in value or "\n" in value or "\r" in value:
        raise VariableRuleError("O valor deve ter uma única linha.")
    return value


def validate_comment(comment: str | None) -> str:
    if comment is None:
        return ""
    if not isinstance(comment, str):
        raise VariableRuleError("Comentário inválido.")
    if len(comment) > COMMENT_MAX_LENGTH:
        raise VariableRuleError(
            f"O comentário pode ter no máximo {COMMENT_MAX_LENGTH} caracteres."
        )
    return comment
