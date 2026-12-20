"""Primitivas locais para TOTP, recuperação e proteção de segredos de identidade."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken


IDENTITY_KEY_ENV = "SAVANNAZ_IDENTITY_KEY"
TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6


class IdentitySecurityError(RuntimeError):
    """Falha controlada na proteção de identidade, sem material secreto."""


def _identity_fernet() -> Fernet:
    value = os.getenv(IDENTITY_KEY_ENV, "").strip()
    if not value:
        raise IdentitySecurityError("Chave de proteção de identidade não configurada.")
    try:
        return Fernet(value.encode("ascii"))
    except Exception as error:
        raise IdentitySecurityError("Chave de proteção de identidade inválida.") from error


def encrypt_identity_secret(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise IdentitySecurityError("Segredo de identidade inválido.")
    return _identity_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_identity_secret(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise IdentitySecurityError("Segredo de identidade protegido inválido.")
    try:
        return _identity_fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except InvalidToken as error:
        raise IdentitySecurityError("Não foi possível recuperar o segredo de identidade.") from error


def generate_totp_secret(byte_count: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(byte_count)).decode("ascii").rstrip("=")


def _decode_base32(secret: str) -> bytes:
    normalized = "".join(secret.upper().split())
    padding = "=" * ((8 - len(normalized) % 8) % 8)
    try:
        return base64.b32decode(normalized + padding, casefold=True)
    except Exception as error:
        raise IdentitySecurityError("Segredo TOTP inválido.") from error


def totp_code(
    secret: str,
    *,
    at_time: int | float | None = None,
    digits: int = TOTP_DIGITS,
    period: int = TOTP_PERIOD_SECONDS,
) -> str:
    timestamp = time.time() if at_time is None else at_time
    counter = int(timestamp // period)
    digest = hmac.new(
        _decode_base32(secret),
        struct.pack(">Q", counter),
        hashlib.sha1,
    ).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def verify_totp(
    secret: str,
    code: str,
    *,
    at_time: int | float | None = None,
    digits: int = TOTP_DIGITS,
    period: int = TOTP_PERIOD_SECONDS,
    window: int = 1,
) -> bool:
    if not isinstance(code, str) or not code.isdigit() or len(code) != digits:
        return False
    timestamp = time.time() if at_time is None else at_time
    return any(
        hmac.compare_digest(
            totp_code(secret, at_time=timestamp + offset * period, digits=digits, period=period),
            code,
        )
        for offset in range(-window, window + 1)
    )


def provisioning_uri(secret: str, username: str, *, issuer: str = "SAVANNAZ Lion") -> str:
    label = quote(f"{issuer}:{username}", safe="")
    query = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": TOTP_DIGITS,
            "period": TOTP_PERIOD_SECONDS,
        }
    )
    return f"otpauth://totp/{label}?{query}"


def hash_email_code(challenge_id: int, user_id: int, code: str) -> str:
    """HMAC do código enviado por e-mail, preso a um desafio e a uma pessoa.

    São só seis dígitos: sem a chave do servidor, um hash comum seria
    descoberto testando o milhão de combinações.
    """

    _identity_fernet()  # recusa chave ausente ou inválida
    key = os.environ[IDENTITY_KEY_ENV].strip().encode("ascii")
    message = f"savannaz:email-code:{challenge_id}:{user_id}:{code}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def email_code_matches(challenge_id: int, user_id: int, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_email_code(challenge_id, user_id, code), stored_hash)


def _normalize_recovery_code(code: str) -> str:
    return "".join(character for character in code.upper() if character.isalnum())


def generate_recovery_codes(count: int = 10) -> list[str]:
    codes: list[str] = []
    while len(codes) < count:
        raw = base64.b32encode(secrets.token_bytes(8)).decode("ascii").rstrip("=")[:12]
        code = f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}"
        if code not in codes:
            codes.append(code)
    return codes


def hash_recovery_code(code: str) -> str:
    normalized = _normalize_recovery_code(code)
    if len(normalized) < 10:
        raise IdentitySecurityError("Código de recuperação inválido.")
    return hashlib.sha256(normalized.encode("ascii")).hexdigest()


def consume_recovery_code(code: str, stored_hashes: list[str]) -> list[str] | None:
    try:
        candidate = hash_recovery_code(code)
    except IdentitySecurityError:
        return None
    for index, stored in enumerate(stored_hashes):
        if hmac.compare_digest(candidate, stored):
            return stored_hashes[:index] + stored_hashes[index + 1 :]
    return None
