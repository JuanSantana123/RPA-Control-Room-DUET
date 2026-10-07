from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


REDACTED = "[REDACTED]"
DEFAULT_SECRET_KEYS = frozenset({
    "password", "senha", "token", "agent_token", "enrollment_token",
    "secret", "api_key", "database_url", "connection_string",
})


def _is_secret_key(key: object, secret_keys: frozenset[str]) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(key).casefold()).strip("_")
    return normalized in secret_keys or any(normalized.endswith(f"_{secret}") for secret in secret_keys)


def redact_mapping(values: Any, secret_keys: frozenset[str] = DEFAULT_SECRET_KEYS) -> Any:
    if isinstance(values, Mapping):
        return {
            key: REDACTED if _is_secret_key(key, secret_keys) else redact_mapping(value, secret_keys)
            for key, value in values.items()
        }
    if isinstance(values, Sequence) and not isinstance(values, (str, bytes, bytearray)):
        return [redact_mapping(value, secret_keys) for value in values]
    return values


def redact_text(value: str, secrets: Sequence[str]) -> str:
    redacted = value
    for secret in sorted((item for item in secrets if item), key=len, reverse=True):
        redacted = redacted.replace(secret, REDACTED)
    return redacted
