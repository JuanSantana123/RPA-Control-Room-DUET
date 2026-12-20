"""Contratos de Administração > Configurações > E-mail."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Endereço simples (local@dominio), só ASCII visível: basta para o SMTP e
# impede quebra de linha nos cabeçalhos.
_ADDRESS = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,187}[A-Za-z0-9])?")
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?")


def clean_email(value: str) -> str:
    value = value.strip()
    local = value.partition("@")[0]
    if not _ADDRESS.fullmatch(value) or ".." in value or local[:1] == "." or local[-1:] == ".":
        raise ValueError("Informe um e-mail válido, como nome@empresa.com.")
    return value


class EmailSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    security: Literal["starttls", "ssl", "none"]
    from_name: str = Field(default="", max_length=120)
    from_address: str = Field(max_length=254)
    auth_mode: Literal["none", "password", "oauth"]
    secret_source: Literal["typed", "credential", "variable"] = "typed"
    username: str | None = Field(default=None, max_length=254)
    # Vazio mantém o segredo já guardado. Nunca é devolvido.
    secret: str | None = Field(default=None, max_length=4000, repr=False)
    credential_id: int | None = None
    credential_username_field: str | None = Field(default=None, max_length=255)
    credential_secret_field: str | None = Field(default=None, max_length=255)
    username_variable: str | None = Field(default=None, max_length=64)
    secret_variable: str | None = Field(default=None, max_length=64)
    oauth_token_url: str = Field(default="", max_length=500)
    oauth_client_id: str = Field(default="", max_length=255)
    oauth_scope: str = Field(default="", max_length=500)
    code_minutes: int = Field(default=10, ge=1, le=60)
    code_attempts: int = Field(default=5, ge=3, le=10)
    resend_seconds: int = Field(default=60, ge=30, le=600)

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        if not _HOST.fullmatch(value):
            raise ValueError("Informe só o endereço do servidor, como smtp.empresa.com.")
        return value

    @field_validator("from_address")
    @classmethod
    def _from_address(cls, value: str) -> str:
        return clean_email(value)

    @field_validator("from_name", "username", "oauth_token_url", "oauth_client_id", "oauth_scope")
    @classmethod
    def _one_line(cls, value: str | None) -> str | None:
        if value and not value.isprintable():
            raise ValueError("Use uma linha só, sem caracteres especiais.")
        return value

    @model_validator(mode="after")
    def _sign_in(self):
        if self.auth_mode == "none":
            return self
        if self.security == "none":
            raise ValueError("Com usuário e senha, escolha STARTTLS ou SSL/TLS.")
        if self.secret_source == "credential":
            if not self.credential_id or not self.credential_secret_field:
                raise ValueError("Escolha a credencial e o campo da senha.")
            if not self.credential_username_field and not self.username:
                raise ValueError("Informe o usuário ou escolha o campo dele na credencial.")
        elif self.secret_source == "variable":
            if not self.secret_variable:
                raise ValueError("Escolha a variável da senha.")
            if not self.username_variable and not self.username:
                raise ValueError("Informe o usuário ou escolha a variável dele.")
        elif not self.username:
            raise ValueError("Informe o usuário ou a caixa de envio.")
        if self.auth_mode == "oauth":
            if not self.oauth_token_url.lower().startswith("https://"):
                raise ValueError("O endereço de token precisa começar com https://.")
            if not self.oauth_client_id or not self.oauth_scope:
                raise ValueError("Informe o ID do aplicativo e o escopo.")
        return self


class EmailCredentialOption(BaseModel):
    id: int
    name: str
    fields: list[str]


class EmailVariableOption(BaseModel):
    name: str
    hidden: bool


class EmailSettingsResponse(BaseModel):
    configured: bool
    ready: bool
    host: str
    port: int
    security: Literal["starttls", "ssl", "none"]
    from_name: str
    from_address: str
    auth_mode: Literal["none", "password", "oauth"]
    secret_source: Literal["typed", "credential", "variable"]
    username: str
    has_secret: bool
    credential_id: int | None
    credential_username_field: str | None
    credential_secret_field: str | None
    username_variable: str | None
    secret_variable: str | None
    oauth_token_url: str
    oauth_client_id: str
    oauth_scope: str
    code_minutes: int
    code_attempts: int
    resend_seconds: int
    tested_at: datetime | None
    updated_at: datetime | None
    users_by_email: int
    credentials: list[EmailCredentialOption]
    variables: list[EmailVariableOption]


class EmailTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: str = Field(max_length=254)

    @field_validator("to")
    @classmethod
    def _to(cls, value: str) -> str:
        return clean_email(value)


class EmailTestResponse(BaseModel):
    status: Literal["success"]
    message: str
    tested_at: datetime


class EmailStatusResponse(BaseModel):
    ready: bool
