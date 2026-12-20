"""Contratos do idioma da ferramenta."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Locale = Literal["pt-BR", "en"]


class DefaultLocaleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_locale: Locale


class DefaultLocaleResponse(BaseModel):
    default_locale: Locale


class UserLocaleRequest(BaseModel):
    """``None`` segue o idioma padrão. O campo é obrigatório para não apagar sem querer."""

    model_config = ConfigDict(extra="forbid")
    locale: Locale | None


class UserLocaleResponse(BaseModel):
    locale: Locale | None
    default_locale: Locale
