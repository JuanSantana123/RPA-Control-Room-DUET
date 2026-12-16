"""Regras de nome, valor, comentário e do arquivo de declaração.

O Robot declara em ``savannaz-variables.json`` os nomes que usa. Esses nomes
viram variáveis de ambiente do processo do Robot, por isso não podem colidir
com variáveis internas do SAVANNAZ nem com as do sistema que o Python e o
Windows precisam para iniciar o processo.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

from core.legacy_compat import LEGACY_ENV_PREFIX

DECLARATION_FILE = "savannaz-variables.json"
DECLARATION_SCHEMA_VERSION = 1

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


def parse_declaration(body: bytes) -> list[str]:
    """Lê o conteúdo de ``savannaz-variables.json`` e devolve os nomes."""

    invalid = f"O arquivo {DECLARATION_FILE} é inválido"
    try:
        data = json.loads(body.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise VariableRuleError(f"{invalid}: não é um JSON UTF-8 válido.") from None
    if not isinstance(data, dict):
        raise VariableRuleError(f"{invalid}: esperado um objeto JSON.")
    if data.get("schema_version") != DECLARATION_SCHEMA_VERSION:
        raise VariableRuleError(f"{invalid}: use \"schema_version\": 1.")
    names = data.get("variables")
    if not isinstance(names, list):
        raise VariableRuleError(f"{invalid}: \"variables\" deve ser uma lista de nomes.")
    declared: list[str] = []
    seen: set[str] = set()
    for item in names:
        if not isinstance(item, str):
            raise VariableRuleError(f"{invalid}: \"variables\" deve ter só textos.")
        name = validate_name(item)
        normalized = normalize_name(name)
        if normalized in seen:
            raise VariableRuleError(f"{invalid}: a variável `{name}` aparece duas vezes.")
        seen.add(normalized)
        declared.append(name)
    return declared


def read_declaration(contents: Mapping[str, bytes]) -> list[str]:
    """Lê a declaração de um mapa caminho→bytes; ausente devolve ``[]``."""

    body = contents.get(DECLARATION_FILE)
    if body is None:
        return []
    return parse_declaration(body)
