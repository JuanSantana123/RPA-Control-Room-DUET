from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentEnrollmentRedeemRequest(BaseModel):
    grant: str = Field(..., min_length=32, max_length=256)
    port: int = Field(..., ge=1024, le=65535)


class AgentEnrollmentRedeemResponse(BaseModel):
    status: Literal["success"]
    bootstrap: dict[str, Any]
