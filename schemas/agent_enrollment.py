from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentEnrollmentRedeemRequest(BaseModel):
    grant: str = Field(..., min_length=32, max_length=256)
    port: int = Field(..., ge=1024, le=65535)
    # Impressão digital SHA-256 do certificado HTTPS gerado pelo instalador do
    # Cheetah. Opcional apenas para instaladores anteriores ao canal seguro.
    tls_cert_sha256: str | None = Field(default=None, max_length=128)


class AgentEnrollmentRedeemResponse(BaseModel):
    status: Literal["success"]
    bootstrap: dict[str, Any]
