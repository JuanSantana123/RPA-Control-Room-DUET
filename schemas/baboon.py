# ============================================================
# SCHEMAS - SAVANNAZ BABOON (MCP)
# ============================================================
#
# Contratos HTTP da administração do MCP.
#
# IMPORTANTE:
#     somente McpTokenCreated carrega o token real, e apenas
#     na resposta de criação. Nenhum outro modelo expõe token
#     ou hash.
# ============================================================

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


McpScope = Literal["read", "read_execute"]
McpRisk = Literal["read", "execute"]


class McpTokenCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80, description="Nome para identificar o token.")
    scope: McpScope = Field(default="read", description="read ou read_execute.")
    expires_in_days: int = Field(default=30, ge=1, le=90, description="Validade em dias (1 a 90).")


class McpTokenSummary(BaseModel):
    id: int
    name: str
    token_prefix: str
    scope: McpScope
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked: bool
    revoked_at: datetime | None


class McpTokenAdminSummary(McpTokenSummary):
    user_id: int
    username: str | None


class McpTokenCreated(McpTokenSummary):
    token: str = Field(..., description="Token completo. Exibido somente nesta resposta.")


class McpToolState(BaseModel):
    name: str
    title: str
    description: str
    risk: McpRisk
    required_permissions: list[str]
    enabled: bool
    role_ids: list[int]
    updated_at: datetime | None
    updated_by_user_id: int | None
    update_reason: str | None


class McpToolUpdate(BaseModel):
    enabled: bool
    role_ids: list[int] = Field(default_factory=list, max_length=200)
    reason: str = Field(..., min_length=3, max_length=500, description="Motivo da mudança.")


class McpRoleOption(BaseModel):
    """Role que pode ser escolhida para uma ferramenta (só id e nome)."""

    id: int
    name: str


class McpGeneralSettings(BaseModel):
    enabled: bool
    calls_per_minute: int
    executions_per_hour: int
    updated_at: datetime | None
    updated_by_user_id: int | None
    update_reason: str | None


class McpGeneralSettingsUpdate(BaseModel):
    enabled: bool
    calls_per_minute: int = Field(default=60, ge=1, le=600)
    executions_per_hour: int = Field(default=20, ge=1, le=500)
    reason: str = Field(..., min_length=3, max_length=500, description="Motivo da mudança.")


class McpAuditEventItem(BaseModel):
    id: int
    created_at: datetime
    event: str
    outcome: str
    actor_user_id: int | None
    actor_username: str | None
    token_prefix: str | None
    tool_name: str | None
    detail: str | None
    reason: str | None
    client_ip: str | None
    request_id: str | None


class McpAuditPage(BaseModel):
    total: int
    items: list[McpAuditEventItem]
